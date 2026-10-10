"""Apply the core, analytics and gold schemas and seed the pos table. Safe to re-run.

Usage: python -m db.init_db
"""

import time
from pathlib import Path

import psycopg2

from db.connection import connect

DB_DIR = Path(__file__).resolve().parent
SCHEMA_FILES = ("postgres_schema.sql", "analytics_schema.sql", "gold_schema.sql")
POS_ROWS = [
    ("n", "noun", True), ("v", "verb", True), ("adj", "adjective", True), ("adv", "adverb", True),
    ("prep", "preposition/postposition", False), ("pron", "pronoun", False), ("det", "determiner", False),
    ("num", "numeral", False), ("conj", "conjunction", False), ("interj", "interjection", False),
    ("dem", "demonstrative", False), ("part", "particle", False),
]


def init_db(conn) -> None:
    with conn.cursor() as cur:
        for name in SCHEMA_FILES:
            cur.execute((DB_DIR / name).read_text())
        cur.executemany("INSERT INTO pos (pos_code, label, open_class) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING", POS_ROWS)
    conn.commit()


def _connect_with_retry(attempts: int = 10, delay: float = 2.0):
    for attempt in range(1, attempts + 1):
        try:
            return connect()
        except psycopg2.OperationalError:
            if attempt == attempts:
                raise
            time.sleep(delay)


if __name__ == "__main__":
    connection = _connect_with_retry()
    try:
        init_db(connection)
        print(f"init_db: applied {', '.join(SCHEMA_FILES)}; pos seeded ({len(POS_ROWS)} rows)")
    finally:
        connection.close()
