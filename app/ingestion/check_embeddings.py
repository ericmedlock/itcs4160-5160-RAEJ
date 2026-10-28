import argparse
import random

from db.init_db import connect

from app.ingestion.embedder import Embedder
from app.services.vector_service import semantic_search


def main():
    parser = argparse.ArgumentParser(
        description="Check stored embeddings and live vector retrieval"
    )

    parser.add_argument(
        "--lang-code",
        default="yopowi",
    )

    args = parser.parse_args()

    embedder = Embedder()
    conn = connect()

    try:
        with conn:
            with conn.cursor() as cursor:
                # Read the current senses so the expected count includes
                # any supplement senses actually loaded into this database.
                cursor.execute(
                    """
                    SELECT
                        s.sense_id,
                        s.lexeme_id,
                        s.gloss_norm
                    FROM sense AS s
                    JOIN lexeme AS x
                        ON x.lexeme_id = s.lexeme_id
                    JOIN lang AS l
                        ON l.lang_id = x.lang_id
                    WHERE l.code = %s
                    ORDER BY s.sense_id
                    """,
                    (args.lang_code,),
                )

                senses = cursor.fetchall()

                # Count embeddings only for the configured provider/model.
                # %% represents a literal SQL wildcard when using psycopg2.
                cursor.execute(
                    """
                    SELECT
                        count(*),
                        count(*) FILTER (
                            WHERE e.embed_text
                                NOT LIKE 'search_document: %%'
                        )
                    FROM sense_embedding AS e
                    JOIN sense AS s
                        ON s.sense_id = e.sense_id
                    JOIN lexeme AS x
                        ON x.lexeme_id = s.lexeme_id
                    JOIN lang AS l
                        ON l.lang_id = x.lang_id
                    WHERE l.code = %s
                      AND e.model = %s
                    """,
                    (
                        args.lang_code,
                        embedder.model_key,
                    ),
                )

                stored, wrong_prefix = cursor.fetchone()

            print("Model:", embedder.model_key)
            print("Expected senses:", len(senses))
            print("Stored embeddings:", stored)
            print("Incorrect prefixes:", wrong_prefix)

            if not senses or stored != len(senses) or wrong_prefix:
                raise RuntimeError(
                    "Embedding coverage or document-prefix check failed"
                )

            # Force vector retrieval so an exact match cannot hide
            # a broken embedding setup.
            results = semantic_search(
                "eat",
                lang=args.lang_code,
                conn=conn,
                embedder=embedder,
                top_k=10,
                vector_only=True,

                # Exploratory setting: do not impose an uncalibrated cutoff.
                threshold=-1.0,
            )

            print("\nVector-only results for eat:")

            for result in results:
                print(
                    result.spelling,
                    round(result.score, 4),
                    result.gloss,
                )

            # Use a fixed seed so rerunning the check samples the same senses
            # when the database contents are unchanged.
            sample = random.Random(42).sample(
                senses,
                min(50, len(senses)),
            )

            hits = 0

            for _, lexeme_id, gloss_norm in sample:
                results = semantic_search(
                    gloss_norm,
                    lang=args.lang_code,
                    conn=conn,
                    embedder=embedder,
                    top_k=5,
                    vector_only=True,
                    threshold=-1.0,
                )

                # Count a hit when the sense's own word appears in the top five.
                if any(
                    result.lexeme_id == lexeme_id
                    for result in results
                ):
                    hits += 1

            print(
                f"\nRecall@5: {hits}/{len(sample)} "
                f"= {hits / len(sample):.3f}"
            )

    finally:
        conn.close()


if __name__ == "__main__":
    main()