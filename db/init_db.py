"""
Database initialization script.

Applies db/postgres_schema.sql and then db/analytics_schema.sql against the
configured Postgres instance (POSTGRES_* env vars, see .env.example), and
seeds the pos lookup table.

Before changing anything it inspects the database:
  - Old placeholder tables (dictionary, language_glosses, dict_2_gloss) are
    obsolete and are dropped without asking.
  - If any current-schema tables already exist, the user chooses to drop and
    re-create them (ALL DATA IN THEM IS LOST) or to stop. Stopping makes no
    changes at all, not even the old-table cleanup.

Everything runs in one transaction: either the whole init succeeds or the
database is left exactly as it was.

Usage:
    python db/init_db.py           # interactive
    python db/init_db.py --yes     # no prompts; re-creates existing tables (scripts/CI)

Exit codes: 0 = initialized, 1 = stopped by the user / non-interactive
without --yes, 2 = error.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Callable, Iterable

import psycopg2
from psycopg2 import sql

DB_DIR = Path(__file__).resolve().parent
SCHEMA_FILES = (DB_DIR / "postgres_schema.sql", DB_DIR / "analytics_schema.sql")

# Obsolete placeholder schema (pre-Sprint 2). Dropped outright.
OLD_TABLES = ("dict_2_gloss", "language_glosses", "dictionary")

# Current schema, listed in safe drop order (children before parents).
ANALYTICS_TABLES = ("fact_translation", "dim_model", "dim_prompt", "dim_date")
CORE_TABLES = (
    "sense_embedding", "derivation_part", "derivation", "sense",
    "lexeme", "grammar_rule", "pos", "lang",
)
NEW_TABLES = ANALYTICS_TABLES + CORE_TABLES
VIEWS = ("v_gloss_candidates",)

# (pos_code, label, open_class) - see the ingestion spec, section 3.1.
POS_SEED = (
    ("n", "noun", True), ("v", "verb", True), ("adj", "adjective", True),
    ("adv", "adverb", True), ("prep", "preposition/postposition", False),
    ("pron", "pronoun", False), ("det", "determiner", False),
    ("num", "numeral", False), ("conj", "conjunction", False),
    ("interj", "interjection", False), ("dem", "demonstrative", False),
    ("part", "particle", False),
)


def connect():
    """Open a connection from POSTGRES_* env vars (loads .env if present)."""
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
        dbname=os.getenv("POSTGRES_DB"),
    )


def existing_tables(cur, names: Iterable[str]) -> list[str]:
    """Return which of `names` exist in the current schema, in the given order."""
    names = list(names)
    cur.execute(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = current_schema() AND table_name = ANY(%s)",
        (names,),
    )
    found = {r[0] for r in cur.fetchall()}
    return [n for n in names if n in found]


def row_counts(cur, tables: Iterable[str]) -> dict[str, int]:
    counts = {}
    for t in tables:
        cur.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(t)))
        counts[t] = cur.fetchone()[0]
    return counts


def confirm_recreate(counts: dict[str, int], dbname: str,
                     input_fn: Callable[[str], str] = input) -> bool:
    """Show what would be lost and ask twice. True only on an explicit yes."""
    print(f"\nThese RAEJ tables already exist in database '{dbname}':")
    for t, n in counts.items():
        print(f"  {t:<20} {n:>8,} rows")
    print("\nRe-creating them DELETES ALL DATA in these tables.")
    choice = input_fn("[r]ecreate or [s]top without changes? [s]: ").strip().lower()
    if choice not in ("r", "recreate"):
        return False
    typed = input_fn(f"Type the database name '{dbname}' to confirm: ").strip()
    if typed != dbname:
        print("Name did not match.")
        return False
    return True


def drop_tables(cur, tables: Iterable[str]) -> None:
    for t in tables:
        cur.execute(sql.SQL("DROP TABLE IF EXISTS {} CASCADE").format(sql.Identifier(t)))


def init_db(conn=None, assume_yes: bool = False,
            input_fn: Callable[[str], str] = input,
            interactive: bool | None = None) -> int:
    """Initialize the database. Returns an exit code (see module docstring)."""
    own_conn = conn is None
    conn = conn or connect()
    if interactive is None:
        interactive = sys.stdin.isatty()
    try:
        with conn.cursor() as cur:
            dbname = conn.get_dsn_parameters().get("dbname", "")
            old = existing_tables(cur, OLD_TABLES)
            new = existing_tables(cur, NEW_TABLES)

            # Decide first, change nothing until the decision is made.
            if new and not assume_yes:
                if not interactive:
                    print("Current-schema tables already exist and no terminal is "
                          "attached. Re-run with --yes to drop and re-create them. "
                          "No changes made.")
                    conn.rollback()
                    return 1
                if not confirm_recreate(row_counts(cur, new), dbname, input_fn):
                    print("Stopped. No changes made.")
                    conn.rollback()
                    return 1

            if old:
                print(f"Dropping obsolete tables: {', '.join(old)}")
                drop_tables(cur, old)
            if new:
                print(f"Dropping current tables for re-create: {', '.join(new)}")
                for v in VIEWS:
                    cur.execute(sql.SQL("DROP VIEW IF EXISTS {}").format(sql.Identifier(v)))
                drop_tables(cur, new)

            for f in SCHEMA_FILES:
                print(f"Applying {f.name}")
                cur.execute(f.read_text(encoding="utf-8"))
            cur.executemany(
                "INSERT INTO pos (pos_code, label, open_class) VALUES (%s, %s, %s) "
                "ON CONFLICT (pos_code) DO NOTHING",
                POS_SEED,
            )
        conn.commit()
        print("Database initialized.")
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        if own_conn:
            conn.close()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Create or re-create the RAEJ Postgres schema.")
    p.add_argument("--yes", action="store_true",
                   help="do not prompt; drop and re-create existing tables")
    args = p.parse_args(argv)
    try:
        return init_db(assume_yes=args.yes)
    except Exception as exc:  # report cleanly; transaction already rolled back
        print(f"init_db failed, no changes made: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
