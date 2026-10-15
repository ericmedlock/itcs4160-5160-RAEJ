"""
Database initialization script.

Applies db/postgres_schema.sql, db/analytics_schema.sql and db/gold_schema.sql
against the configured Postgres instance (POSTGRES_* env vars, see
.env.example), and seeds the pos lookup table.

Two modes:
  - Default (what `docker compose up` runs every time): apply the schema in
    place. Every statement is idempotent (CREATE ... IF NOT EXISTS, ALTER ...
    ADD COLUMN IF NOT EXISTS), so existing data is kept and new columns are
    added. Never prompts, never drops current tables.
  - Re-create (--recreate, or --yes): drop the current tables and the gold
    schema, then create them again. ALL DATA IN THEM IS LOST. --recreate asks
    twice first; --yes skips the questions (scripts/CI). Without a terminal and
    without --yes it stops.

In both modes the old placeholder tables (dictionary, language_glosses,
dict_2_gloss) are obsolete and are dropped without asking, except when the
user stops a re-create (then nothing changes at all).

Everything runs in one transaction: either the whole init succeeds or the
database is left exactly as it was.

The pgvector extension must be installed on the server (it is in the
pgvector/pgvector:pg16 image). On an external Postgres without it, init stops
before changing anything, with a message saying how to fix it.

Usage:
    python -m db.init_db              # apply in place (safe to re-run)
    python -m db.init_db --recreate   # drop and re-create, asks first
    python -m db.init_db --yes        # drop and re-create, no prompts

Exit codes: 0 = initialized, 1 = stopped by the user / non-interactive
without --yes, 2 = error.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Callable, Iterable

import psycopg2
from psycopg2 import sql

from db.connection import connect

DB_DIR = Path(__file__).resolve().parent
SCHEMA_FILES = (DB_DIR / "postgres_schema.sql", DB_DIR / "analytics_schema.sql", DB_DIR / "gold_schema.sql")

# Obsolete placeholder schema (pre-Sprint 2). Dropped outright.
OLD_TABLES = ("dict_2_gloss", "language_glosses", "dictionary")

# Current schema, listed in safe drop order (children before parents).
ANALYTICS_TABLES = ("fact_translation", "dim_run", "dim_model", "dim_prompt", "dim_date")
CORE_TABLES = (
    "sense_embedding", "derivation_part", "derivation", "sense",
    "lexeme", "grammar_rule", "pos", "lang",
)
NEW_TABLES = ANALYTICS_TABLES + CORE_TABLES
VIEWS = ("v_gloss_candidates",)
GOLD_SCHEMA = "gold"  # Spark Gold tables (db/gold_schema.sql); dropped as a whole on re-create

# (pos_code, label, open_class) - see the ingestion spec, section 3.1.
POS_SEED = (
    ("n", "noun", True), ("v", "verb", True), ("adj", "adjective", True),
    ("adv", "adverb", True), ("prep", "preposition/postposition", False),
    ("pron", "pronoun", False), ("det", "determiner", False),
    ("num", "numeral", False), ("conj", "conjunction", False),
    ("interj", "interjection", False), ("dem", "demonstrative", False),
    ("part", "particle", False),
)


class PgVectorMissingError(RuntimeError):
    """The Postgres server has no pgvector package, so sense_embedding (vector(768)) cannot be created."""


def check_pgvector(cur, server: str) -> None:
    cur.execute("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")
    if cur.fetchone() is None:
        raise PgVectorMissingError(
            f"The pgvector extension is not available on the Postgres server at {server}. RAEJ stores embeddings in "
            "a vector(768) column, so it needs pgvector. Fix: use the pgvector/pgvector:pg16 image (or the bundled "
            "postgres service), or install pgvector on that server (e.g. apt install postgresql-16-pgvector) and "
            "re-run init_db. No changes were made."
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


def init_db(conn=None, recreate: bool = False, assume_yes: bool = False,
            input_fn: Callable[[str], str] = input,
            interactive: bool | None = None) -> int:
    """Initialize the database. Returns an exit code (see module docstring).

    assume_yes implies recreate (the team's original `--yes` meaning).
    """
    recreate = recreate or assume_yes
    own_conn = conn is None
    conn = conn or connect()
    if interactive is None:
        interactive = sys.stdin.isatty()
    try:
        with conn.cursor() as cur:
            dsn = conn.get_dsn_parameters()
            dbname = dsn.get("dbname", "")
            check_pgvector(cur, f"{dsn.get('host', '?')}:{dsn.get('port', '5432')}/{dbname}")
            old = existing_tables(cur, OLD_TABLES)
            new = existing_tables(cur, NEW_TABLES) if recreate else []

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
            if recreate:
                if new:
                    print(f"Dropping current tables for re-create: {', '.join(new)}")
                for v in VIEWS:
                    cur.execute(sql.SQL("DROP VIEW IF EXISTS {}").format(sql.Identifier(v)))
                drop_tables(cur, new)
                cur.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(GOLD_SCHEMA)))

            for f in SCHEMA_FILES:
                print(f"Applying {f.name}")
                cur.execute(f.read_text(encoding="utf-8"))
            cur.executemany(
                "INSERT INTO pos (pos_code, label, open_class) VALUES (%s, %s, %s) "
                "ON CONFLICT (pos_code) DO NOTHING",
                POS_SEED,
            )
        conn.commit()
        print(f"Database initialized ({'re-created' if recreate else 'applied in place'}; pos seeded, {len(POS_SEED)} rows).")
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        if own_conn:
            conn.close()


def _connect_with_retry(attempts: int = 10, delay: float = 2.0):
    """The ingest container can start before Postgres accepts connections."""
    for attempt in range(1, attempts + 1):
        try:
            return connect()
        except psycopg2.OperationalError:
            if attempt == attempts:
                raise
            time.sleep(delay)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Create, upgrade or re-create the RAEJ Postgres schema.")
    p.add_argument("--recreate", action="store_true",
                   help="drop and re-create existing tables (asks first)")
    p.add_argument("--yes", action="store_true",
                   help="do not prompt; drop and re-create existing tables")
    args = p.parse_args(argv)
    try:
        conn = _connect_with_retry()
        try:
            return init_db(conn, recreate=args.recreate, assume_yes=args.yes)
        finally:
            conn.close()
    except Exception as exc:  # report cleanly; transaction already rolled back
        print(f"init_db failed, no changes made: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
