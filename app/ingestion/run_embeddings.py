import argparse
import json

from db.init_db import connect

from app.ingestion.embedder import Embedder
from app.ingestion.embed_and_index import embed_and_index


def run(lang_code, *, embedder=None):
    # Receive a language code and optionally an embedder supplied by a test.
    # Otherwise read the provider/model settings from .env.
    embedder = embedder or Embedder()

    # Reuse the existing database connector.
    # Calling connect() does not initialize or recreate tables.
    conn = connect()

    try:
        # Read senses directly from Postgres and commit vector batches.
        return embed_and_index(
            conn,
            lang_code,
            embedder,
        )
    finally:
        # Always close the connection, even when a batch fails.
        conn.close()


def main():
    parser = argparse.ArgumentParser(
        description="Embed new or changed stored dictionary senses"
    )

    parser.add_argument(
        "--lang-code",
        default="yopowi",
    )

    args = parser.parse_args()

    report = run(args.lang_code)

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()