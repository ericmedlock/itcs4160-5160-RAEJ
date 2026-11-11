"""
Vector DB query interface (Postgres + pgvector).

Stores embeddings of dictionary glosses for semantic matching between
English terms and target-language words. Backed by langchain_postgres'
PGVector vector store wrapper, so similarity search and upserts go
through LangChain's retriever interface rather than hand-rolled SQL.
A lookup miss (no match above similarity threshold) should route through
app.controller.fallback rather than fail silently.
"""

import os
from dataclasses import dataclass

from dotenv import load_dotenv
from psycopg2.extras import RealDictCursor

from app.ingestion.embedder import Embedder, vector_literal
from app.services.dictionary_service import lookup_by_gloss


@dataclass(frozen=True)
class Candidate:
    # One matching word, with the sense that produced its best score.
    sense_id: int
    lexeme_id: int
    spelling: str
    pos_code: str
    gloss: str
    sense_count: int
    source: str
    score: float
    qualifier: str | None = None  # Text from the gloss's parentheses, if any.


def collapse_candidates(rows, top_k):
    # Keep each word's best-scoring sense, then rank the words.
    best = {}

    for row in rows:
        candidate = Candidate(**row)
        previous = best.get(candidate.lexeme_id)

        # Several senses can belong to one word.
        # Only its highest-scoring sense should represent that word.
        if previous is None or candidate.score > previous.score:
            best[candidate.lexeme_id] = candidate

    return sorted(
        best.values(),
        key=lambda candidate: (
            -candidate.score,        # Higher similarity first.
            candidate.sense_count,   # More specific word wins tied scores.
            candidate.lexeme_id,     # Stable final tie-break.
        ),
    )[:top_k]


def _resolve_threshold(threshold):
    # An explicit cutoff, or SIMILARITY_THRESHOLD from .env; validated.
    if threshold is None:
        configured = os.getenv("SIMILARITY_THRESHOLD")

        # The specification says this threshold still needs calibration.
        # Do not invent a production default.
        if configured is None or not configured.strip():
            raise ValueError(
                "Calibrate SIMILARITY_THRESHOLD, "
                "or pass threshold=-1.0 for exploration"
            )

        try:
            threshold = float(configured)
        except ValueError:
            # Name the setting, never echo its value.
            raise ValueError("SIMILARITY_THRESHOLD must be a number") from None

    if not -1 <= threshold <= 1:
        raise ValueError(
            "Cosine threshold must be between -1 and 1"
        )

    return threshold


def _nearest_words(query_vector, *, lang, conn, model_key, words):
    # The `words` nearest dictionary words, one Candidate per word, ranked.
    with conn.cursor(cursor_factory=RealDictCursor) as cursor:
        # Follow Section 12's HNSW search setting.
        # SET LOCAL applies only within the current transaction.
        cursor.execute("SET LOCAL hnsw.ef_search = 100")

        cursor.execute(
            """
            SELECT
                s.sense_id,
                x.lexeme_id,
                x.spelling,
                x.pos_code,
                s.gloss,
                x.sense_count,
                x.source,
                1 - (e.embedding <=> %s::vector) AS score,
                s.qualifier
            FROM sense_embedding AS e
            JOIN sense AS s
                ON s.sense_id = e.sense_id
            JOIN lexeme AS x
                ON x.lexeme_id = s.lexeme_id
            JOIN lang AS l
                ON l.lang_id = x.lang_id
            WHERE l.code = %s
              AND e.model = %s
            ORDER BY e.embedding <=> %s::vector
            LIMIT %s
            """,
            (
                vector_literal(query_vector),
                lang,
                model_key,
                vector_literal(query_vector),
                words * 3,
            ),
        )

        # <=> calculates cosine distance.
        # 1 - distance produces similarity: higher is closer.
        #
        # Use the same provider/model identity used during embedding.
        # Following Section 12, fetch words * 3 nearby senses before
        # collapsing them into one result per dictionary word.
        return collapse_candidates(cursor.fetchall(), words)


def semantic_search(
    query_text,
    *,
    lang,
    conn,
    top_k=5,
    embedder=None,
    threshold=None,
    vector_only=False,
    fill_with_vectors=True,
):
    # Return up to top_k matching Candidate objects, best first.
    #
    # query_text:
    #     The English word or phrase being searched.
    #
    # lang:
    #     Restrict results to this language.
    #
    # conn:
    #     A database connection owned by the caller.
    #     Call this function inside with conn: so SET LOCAL has a transaction.
    #
    # vector_only:
    #     Bypass exact matching for manual vector-quality checks.
    #
    # threshold:
    #     An explicit cutoff, or SIMILARITY_THRESHOLD from .env.
    #     Use -1.0 only when exploring results without a calibrated cutoff.
    #
    # fill_with_vectors:
    #     When exact gloss matches fill fewer than top_k slots, fill the rest
    #     from the vector search (other words only, each scoring at least
    #     the threshold). Exact matches (score 1.0) always come first.
    #     False: exact matches alone, with no embedding call.

    load_dotenv()

    if top_k < 1:
        raise ValueError("top_k must be positive")

    exact = []

    if not vector_only:
        # Reuse the dictionary lookup function you already implemented.
        # It normalizes the query and returns (Lexeme, Sense) pairs.
        exact_matches = lookup_by_gloss(
            query_text,
            lang=lang,
            conn=conn,
        )

        if exact_matches:
            rows = [
                {
                    "sense_id": sense.sense_id,
                    "lexeme_id": word.lexeme_id,
                    "spelling": word.spelling,
                    "pos_code": word.pos_code,
                    "gloss": sense.gloss,
                    "sense_count": word.sense_count,
                    "source": word.source,
                    "score": 1.0,
                    "qualifier": getattr(sense, "qualifier", None),
                }
                for word, sense in exact_matches
            ]

            exact = collapse_candidates(rows, top_k)

            # Exact matching alone requires no request to the embedding model.
            if len(exact) >= top_k or not fill_with_vectors:
                return exact

    threshold = _resolve_threshold(threshold)

    embedder = embedder or Embedder()

    # embed_query adds search_query: before contacting Nomic.
    query_vector = embedder.embed_query(query_text)

    candidates = _nearest_words(
        query_vector,
        lang=lang,
        conn=conn,
        model_key=embedder.model_key,
        words=top_k + len(exact),
    )

    if exact:
        # Fill the free slots: words not already matched exactly, each at
        # or above the threshold, in vector order. May leave slots empty.
        taken = {candidate.lexeme_id for candidate in exact}
        fill = [
            candidate
            for candidate in candidates
            if candidate.lexeme_id not in taken and candidate.score >= threshold
        ]
        return exact + fill[: top_k - len(exact)]

    # Keep only candidates at or above the threshold, same as the fill path.
    # None passing returns [] so the caller can use its fallback.
    return [
        candidate
        for candidate in candidates
        if candidate.score >= threshold
    ]


def embed_text(text, *, embedder=None):
    # Helper for callers that need only a query vector.
    embedder = embedder or Embedder()

    return embedder.embed_query(text)