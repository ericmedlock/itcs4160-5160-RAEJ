import os
import uuid

import psycopg2
import pytest

from db.connection import connection_params


@pytest.fixture(scope="session")
def pg_params():
    """A fresh Postgres database per test session, with the schema applied by db.init_db."""
    admin = connection_params()
    try:
        admin_conn = psycopg2.connect(**admin, connect_timeout=3)
    except psycopg2.OperationalError as exc:
        # RAEJ_REQUIRE_DB=1 (set in the app container) turns a missing database into a failure, not a skip.
        if os.environ.get("RAEJ_REQUIRE_DB") == "1":
            pytest.fail(f"Postgres unreachable: {exc}")
        pytest.skip(f"Postgres unreachable: {exc}")
    admin_conn.autocommit = True
    name = f"raej_test_{uuid.uuid4().hex[:8]}"
    with admin_conn.cursor() as cur:
        cur.execute(f'CREATE DATABASE "{name}"')
    params = {**admin, "dbname": name}

    from db.init_db import init_db

    conn = psycopg2.connect(**params)
    try:
        init_db(conn)
    finally:
        conn.close()

    yield params

    with admin_conn.cursor() as cur:
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    admin_conn.close()


@pytest.fixture(scope="session")
def registry():
    """LanguageRegistry built from the real source files, no database (ids follow CSV order)."""
    from pathlib import Path

    from app.ingestion.parse_dictionary import parse_dictionary_source
    from app.ingestion.parse_grammar import compute_collisions, parse_grammar_source
    from app.registry import LanguageRegistry

    data = Path(__file__).resolve().parents[1] / "data" / "conlang"
    lexemes = parse_dictionary_source(data / "YopowiDictionary.csv", "yopowi")
    rules = parse_grammar_source(data / "Yopowi.vulgar", "yopowi", "Yopowi")
    rules += compute_collisions(rules, lexemes)
    return LanguageRegistry.from_records("yopowi", "Yopowi", lexemes, rules)


@pytest.fixture(scope="session")
def grammar():
    """Grammar built from the real .vulgar file, no database. The app itself reads grammar from Postgres per request."""
    from pathlib import Path

    from app.grammar import Grammar
    from app.ingestion.parse_dictionary import parse_dictionary_source
    from app.ingestion.parse_grammar import compute_collisions, parse_grammar_source
    from app.models.schemas import GrammarRule

    data = Path(__file__).resolve().parents[1] / "data" / "conlang"
    lexemes = parse_dictionary_source(data / "YopowiDictionary.csv", "yopowi")
    rules = parse_grammar_source(data / "Yopowi.vulgar", "yopowi", "Yopowi")
    rules += compute_collisions(rules, lexemes)
    return Grammar([GrammarRule(rule_key=r.rule_key, lang="yopowi", kind=r.kind, concept_tags=r.concept_tags, doc=r.doc) for r in rules])


@pytest.fixture(scope="session")
def grammar_source(grammar):
    from tests.fakes import StaticGrammarSource

    return StaticGrammarSource(grammar)


@pytest.fixture
def pg_conn(pg_params):
    conn = psycopg2.connect(**pg_params)
    yield conn
    conn.rollback()
    conn.close()
