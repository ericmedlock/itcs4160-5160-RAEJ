"""
Grammar DB query interface (Postgres grammar_rule table, JSONB docs).

Every function queries Postgres when it is called, scoped to ONE language.
There is deliberately NO in-memory registry or startup cache:
  - the LLM call dominates request latency, so caching saves nothing noticeable;
  - queries always see the latest ingest (no reload/restart after re-ingesting);
  - with many languages, nothing is loaded that isn't asked for, and one bad
    language can't block app startup.
If profiling ever shows a need, add caching INSIDE these functions; callers
don't change. Spec: RAEJ_Ingestion_Spec.txt, section 7.10.

Callers:
  - app.controller.foreign_parser -> get_morphology_info
  - app.controller.translator     -> get_grammar_rules, get_rules_by_kind
  - baseline context builder      -> get_all_rules

All functions take `lang` = lang.code (e.g. "yopowi"). An unknown lang
raises ValueError; it never returns an empty list silently.
"""

"""Language-scoped grammar lookups with SQL on every call."""

import os
import unicodedata
from contextlib import contextmanager
from threading import Lock

import psycopg2
from dotenv import load_dotenv
from psycopg2 import sql
from psycopg2.extras import Json, RealDictCursor
from psycopg2.pool import ThreadedConnectionPool

from app.models.schemas import GrammarRule


_pool = None
_pool_lock = Lock()
# One process-wide connection pool.
# The lock prevents two threads from creating it simultaneously.

def get_pool():
    """Create the pool when the first query needs it."""

    global _pool

    with _pool_lock:
        if _pool is None:
            load_dotenv()

            _pool = ThreadedConnectionPool(
                minconn=1,
                maxconn=5,
                host=os.getenv("POSTGRES_HOST", "localhost"),
                port=int(os.getenv("POSTGRES_PORT", "5432")),
                user=os.getenv("POSTGRES_USER"),
                password=os.getenv("POSTGRES_PASSWORD"),
                dbname=os.getenv("POSTGRES_DB"),
            )
            # Use the same connection settings as the existing app.
            # The pool size is an implementation choice.

    return _pool

def close_pool() -> None:
    """Close pooled connections when the application shuts down."""

    global _pool

    with _pool_lock:
        if _pool is not None:
            _pool.closeall()
            _pool = None

@contextmanager
def grammar_connection():
    """Borrow a connection for one lookup."""

    pool = get_pool()
    conn = pool.getconn()
    for _ in range(pool.maxconn):
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1")
            conn.rollback()
            break
        except (psycopg2.OperationalError, psycopg2.InterfaceError):
            # Pooled connections from before a Postgres restart are dead: drop each, take another.
            pool.putconn(conn, close=True)
            conn = pool.getconn()

    try:
        with conn:
            yield conn
            # Finish the transaction on success or roll back on failure.
    finally:
        pool.putconn(conn)
        # Return the connection even when the lookup raises an error.

def query_rules(
    lang: str,
    condition,
    parameters: tuple,
    order_by,
) -> list[GrammarRule]:
    """Execute a grammar query after verifying the language."""

    with grammar_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                "SELECT lang_id FROM lang WHERE code = %s",
                (lang,),
            )

            language = cursor.fetchone()

            if language is None:
                raise ValueError(f"Unknown language: {lang!r}")
                # An unknown language must not silently return [].

            statement = sql.SQL(
                """
                SELECT g.*
                FROM grammar_rule AS g
                WHERE g.lang_id = %s
                  AND ({condition})
                ORDER BY {order_by}
                """
            ).format(
                condition=condition,
                order_by=order_by,
            )
            # condition and order_by are internal SQL fragments.
            # User-supplied values are passed separately below.

            cursor.execute(
                statement,
                (language["lang_id"],) + parameters,
            )

            return [
                GrammarRule(**row)
                for row in cursor.fetchall()
            ]

def get_grammar_rules(
    concept_tags: list[str],
    lang: str,
) -> list[GrammarRule]:
    """Find rules containing ALL requested tags."""

    return query_rules(
        lang,
        sql.SQL("g.concept_tags @> %s::text[]"),
        (concept_tags,),
        sql.SQL("g.rule_key"),
    )
    # @> tests whether the stored array contains every requested tag.

def get_rules_by_kind(
    kind: str,
    lang: str,
) -> list[GrammarRule]:
    """Find all rules of one category."""

    return query_rules(
        lang,
        sql.SQL("g.kind = %s"),
        (kind,),
        sql.SQL("g.rule_key"),
    )

def get_rules_except_kind(
    kind: str,
    lang: str,
) -> list[GrammarRule]:
    """Return all rules not of one category, ordered by category and key."""

    return query_rules(
        lang,
        sql.SQL("g.kind <> %s"),
        (kind,),
        sql.SQL("g.kind, g.rule_key"),
    )

def get_all_rules(lang: str) -> list[GrammarRule]:
    """Return all rules, ordered by category and key."""

    return query_rules(
        lang,
        sql.SQL("TRUE"),
        (),
        sql.SQL("g.kind, g.rule_key"),
    )

def get_morphology_info(
    ipa_segment: str,
    lang: str,
) -> dict:
    """Find matching morphology rules and collision information."""

    ipa_segment = unicodedata.normalize("NFC", ipa_segment)

    rules = query_rules(
        lang,
        sql.SQL(
            """
            (
                g.kind IN ('affix', 'particle')
                AND g.doc @> %s::jsonb
            )
            OR (
                g.kind = 'collision'
                AND g.rule_key = %s
            )
            """
        ),
        (
            Json({"allomorphs": [{"ipa": ipa_segment}]}),
            f"COLLISION.{ipa_segment}",
        ),
        sql.SQL("g.rule_key"),
    )
    # Test containment on the whole doc column so the existing
    # GIN index on doc can support this lookup.

    return {
        "rules": [
            rule for rule in rules
            if rule.kind in {"affix", "particle"}
        ],
        "collisions": [
            rule for rule in rules
            if rule.kind == "collision"
        ],
    }
    # The spec requires both kinds of information.
    # These two return-dictionary keys are an implementation choice.