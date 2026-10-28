"""
Build-time: generate embeddings for dictionary glosses and load them into
the Vector DB, linked to the corresponding Dictionary DB entries by ID.
Uses LangChain's PGVector vector store (langchain_postgres) to write
embeddings, so upserts go through the same abstraction
app.services.vector_service reads from.

Must be idempotent: re-running against unchanged source data should not
create duplicate vector rows.
"""
import time

from app.ingestion.embedder import (
    DOCUMENT_PREFIX,
    vector_literal,
)


def sense_embed_text(gloss, pos_label):
    # Build the exact document string required by the backlog.
    #
    # gloss comes from sense.gloss, including qualifiers in parentheses.
    # pos_label comes from pos.label, such as "noun" rather than "n".
    #
    # Example:
    # search_document: button (pushbutton) [noun]
    return f"{DOCUMENT_PREFIX}{gloss} [{pos_label}]"


def embed_and_index(
    conn,
    lang_code,
    embedder,
    *,
    batch_size=64,
):
    # Embed new or changed senses.
    #
    # conn:
    #     A dedicated, idle psycopg2 connection.
    #
    # lang_code:
    #     The language to process, such as "yopowi".
    #
    # embedder:
    #     An object providing model_key and embed_documents().
    #
    # Returns:
    #     Counts of new, updated, and unchanged embeddings.
    #
    # The caller owns and closes conn.
    # Do not call this inside the dictionary ingestion transaction.

    if conn.autocommit:
        raise ValueError(
            "Use a connection with autocommit disabled"
        )

    if not 1 <= batch_size <= 64:
        raise ValueError(
            "batch_size must be between 1 and 64"
        )

    started = time.perf_counter()

    with conn:
        with conn.cursor() as cursor:
            # Read every sense for the requested language.
            #
            # LEFT JOIN keeps senses that have no embedding yet.
            # It only finds existing embeddings for this provider/model.
            cursor.execute(
                """
                SELECT
                    s.sense_id,
                    s.gloss,
                    p.label,
                    e.embed_text
                FROM sense AS s
                JOIN lexeme AS x
                    ON x.lexeme_id = s.lexeme_id
                JOIN lang AS l
                    ON l.lang_id = x.lang_id
                JOIN pos AS p
                    ON p.pos_code = x.pos_code
                LEFT JOIN sense_embedding AS e
                    ON e.sense_id = s.sense_id
                   AND e.model = %s
                WHERE l.code = %s
                ORDER BY s.sense_id
                """,
                (
                    embedder.model_key,
                    lang_code,
                ),
            )

            rows = cursor.fetchall()

    # No source filter is applied, so supplement senses are included.
    if not rows:
        raise ValueError(
            "No stored senses for this language; "
            "run dictionary ingestion first"
        )

    report = {
        "embedded": 0,
        "updated": 0,
        "unchanged": 0,
        "total": len(rows),
        "model": embedder.model_key,
    }

    pending = []

    for sense_id, gloss, pos_label, existing in rows:
        # For this sprint, prepare the document from the stored sense and POS.
        desired = sense_embed_text(gloss, pos_label)

        if (
            not isinstance(desired, str)
            or not desired.startswith(DOCUMENT_PREFIX)
        ):
            raise ValueError(
                f"Sense {sense_id}: embedding text must start with "
                f"{DOCUMENT_PREFIX!r}"
            )

        if existing == desired:
            # Same text and same provider/model means no new request is needed.
            report["unchanged"] += 1
        else:
            # Remember the sense ID, full document, and whether it already existed.
            pending.append(
                (
                    sense_id,
                    desired,
                    existing is not None,
                )
            )

    for start in range(0, len(pending), batch_size):
        batch = pending[start:start + batch_size]

        # The full stored document already has search_document: .
        # Remove it from the temporary request input because
        # embed_documents() adds that prefix itself.
        #
        # The document saved to Postgres keeps its prefix.
        texts = [
            record[1][len(DOCUMENT_PREFIX):]
            for record in batch
        ]

        vectors = embedder.embed_documents(texts)

        if len(vectors) != len(batch):
            raise ValueError(
                "Embedder returned the wrong number of vectors"
            )

        # Commit this batch only after every write succeeds.
        # If it fails, this batch rolls back; earlier batches remain saved.
        with conn:
            with conn.cursor() as cursor:
                for record, vector in zip(batch, vectors):
                    sense_id, desired, was_existing = record

                    cursor.execute(
                        """
                        INSERT INTO sense_embedding (
                            sense_id,
                            model,
                            embed_text,
                            embedding
                        )
                        VALUES (%s, %s, %s, %s::vector)
                        ON CONFLICT (sense_id, model)
                        DO UPDATE SET
                            embed_text = EXCLUDED.embed_text,
                            embedding = EXCLUDED.embedding
                        """,
                        (
                            sense_id,
                            embedder.model_key,
                            desired,
                            vector_literal(vector),
                        ),
                    )

                    # %s keeps values separate from SQL instructions.
                    # ::vector converts the supplied text into pgvector.
                    #
                    # The conflict key keeps one row per sense and model.
                    # Rows belonging to other models are not changed.

        # Count results only after the batch successfully commits.
        for _, _, was_existing in batch:
            if was_existing:
                report["updated"] += 1
            else:
                report["embedded"] += 1

    report["seconds"] = round(
        time.perf_counter() - started,
        3,
    )

    return report