"""
Load a Vulgar Lang dictionary CSV into Postgres (lang, lexeme, sense).

A minimal slice of the ingestion spec (RAEJ_Ingestion_Spec.txt, section 5),
enough for the single-word SQL lookup on the home page. Not done here yet:
derivations, supplement rows, stale-row cleanup, grammar and embeddings.

Creates the schema first (db/init_db.py) if it doesn't exist. Idempotent:
lexemes are keyed by source_row_hash, so a re-run inserts nothing new.
docker compose does not run this; it loads db/raej_demo_seed.sql, which is a
pg_dump of a database filled by this script (see that file's header).

Usage:
    python -m app.ingestion.load_dictionary          # Yopowi defaults
    python -m app.ingestion.load_dictionary --csv PATH --lang-code CODE --lang-name NAME
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
import unicodedata
from pathlib import Path

from app.ingestion.parse_dictionary import normalize_gloss, split_senses
from db import init_db

DEFAULT_CSV = Path(__file__).resolve().parents[2] / "data" / "conlang" / "YopowiDictionary.csv"


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def load_dictionary(conn, csv_path: Path, lang_code: str, lang_name: str) -> int:
    """Insert lexemes and senses not already loaded. Returns the number of new lexemes."""
    added = 0
    with conn.cursor() as cur, open(csv_path, encoding="utf-8-sig", newline="") as f:
        cur.execute(
            "INSERT INTO lang (code, name) VALUES (%s, %s) "
            "ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name RETURNING lang_id",
            (lang_code, lang_name),
        )
        lang_id = cur.fetchone()[0]
        for row in csv.DictReader(f):
            spelling, pron = row["Yopowi"], row["Pronunciation"]
            pos, english = row["Part of speech"], row["English"]
            senses = split_senses(english)
            row_hash = hashlib.sha1(
                f"{lang_code}|{spelling}|{pron}|{pos}|{english}".encode("utf-8")
            ).hexdigest()
            cur.execute(
                "INSERT INTO lexeme (lang_id, spelling, ipa, pos_code, raw_english, "
                "sense_count, source_row_hash) VALUES (%s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (lang_id, source_row_hash) DO NOTHING RETURNING lexeme_id",
                (lang_id, _nfc(spelling), _nfc(pron.strip("/")), pos.rstrip("."),
                 english, len(senses), row_hash),
            )
            inserted = cur.fetchone()
            if inserted is None:
                continue  # already loaded
            added += 1
            for order, gloss in enumerate(senses, start=1):
                gloss_norm, qualifier = normalize_gloss(gloss)
                cur.execute(
                    "INSERT INTO sense (lexeme_id, sense_order, gloss, gloss_norm, qualifier) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (inserted[0], order, gloss, gloss_norm, qualifier),
                )
    conn.commit()
    return added


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Load a dictionary CSV into Postgres.")
    p.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    p.add_argument("--lang-code", default="yopowi")
    p.add_argument("--lang-name", default="Yopowi")
    args = p.parse_args(argv)

    conn = init_db.connect()
    try:
        with conn.cursor() as cur:
            schema_missing = not init_db.existing_tables(cur, ["lexeme"])
        conn.rollback()
        if schema_missing and init_db.init_db(conn, interactive=False) != 0:
            return 1
        added = load_dictionary(conn, args.csv, args.lang_code, args.lang_name)
    finally:
        conn.close()
    print(f"Loaded {added} new lexemes for {args.lang_code} from {args.csv.name}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
