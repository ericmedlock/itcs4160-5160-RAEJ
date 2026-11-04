"""Tests for backlog 2: grammar ingestion and SQL grammar lookups."""

from collections import Counter
from contextlib import contextmanager
from pathlib import Path

import pytest

from db.init_db import connect
from app.ingestion.load import load_grammar, upsert_lang
from app.ingestion.parse_dictionary import parse_dictionary_source
from app.ingestion.parse_grammar import (
    compute_collisions,
    flatten_grammar_ops,
    parse_allomorphs,
    parse_grammar_source,
)
from app.services import grammar_service


ROOT = Path(__file__).resolve().parents[1]

DICTIONARY = ROOT / "data/conlang/YopowiDictionary.csv"
VULGAR = ROOT / "data/conlang/Yopowi.vulgar"

EXPECTED_KINDS = {
    "affix": 34,
    "particle": 2,
    "pronoun_set": 1,
    "possessive_set": 1,
    "orthography": 1,
    "typology": 1,
    "collision": 28,
}


@pytest.fixture(scope="module")
def prepared_rules():
    """Prepare grammar and collisions from the actual source files."""

    entries = parse_dictionary_source(
        DICTIONARY,
        "yopowi",
    )

    rules = parse_grammar_source(
        VULGAR,
        "yopowi",
        "Yopowi",
    )

    # Collision detection compares grammar forms against dictionary IPA.
    words = [
        {
            "spelling": entry.spelling,
            "ipa": entry.ipa,
            "senses": entry.senses,
        }
        for entry in entries
    ]

    collisions = compute_collisions(
        rules,
        words,
    )

    return rules + collisions


def test_editor_fragments_become_complete_lines():
    """Join editor fragments while preserving heading information."""

    operations = [
        {"insert": "Past "},
        {"insert": "tense"},
        {
            "insert": "\n",
            "attributes": {"header": 2},
        },
        {"insert": "Final text"},
    ]

    assert flatten_grammar_ops(operations) == [
        {
            "text": "Past tense",
            "attributes": {"header": 2},
        },
        {
            "text": "Final text",
            "attributes": {},
        },
    ]


@pytest.mark.parametrize(
    "cell, expected",
    [
        (
            "-",
            [],
        ),
        (
            "ʧa-",
            [
                {
                    "ipa": "ʧa",
                    "position": "prefix",
                },
            ],
        ),
        (
            "-sk",
            [
                {
                    "ipa": "sk",
                    "position": "suffix",
                },
            ],
        ),
        (
            "ᵐba -",
            [
                {
                    "ipa": "ᵐba",
                    "position": "before_verb",
                },
            ],
        ),
        (
            "IF #V THEN ⁿd- ELSE ⁿdi-",
            [
                {
                    "if": "#V",
                    "ipa": "ⁿd",
                    "position": "prefix",
                },
                {
                    "else": True,
                    "ipa": "ⁿdi",
                    "position": "prefix",
                },
            ],
        ),
        (
            "IF V# THEN -s ELSE -is",
            [
                {
                    "if": "V#",
                    "ipa": "s",
                    "position": "suffix",
                },
                {
                    "else": True,
                    "ipa": "is",
                    "position": "suffix",
                },
            ],
        ),
    ],
)
def test_allomorph_forms(cell, expected):
    """Check the supported affix and particle formats."""

    assert parse_allomorphs(cell) == expected


def test_prepared_rule_counts(prepared_rules):
    """The source must produce 68 unique rules with the required kinds."""

    assert len(prepared_rules) == 68

    assert Counter(
        rule.kind for rule in prepared_rules
    ) == EXPECTED_KINDS

    assert len(
        {rule.rule_key for rule in prepared_rules}
    ) == 68


def test_known_rule_documents(prepared_rules):
    """Check the past-tense forms and the future-particle collision."""

    rules_by_key = {
        rule.rule_key: rule
        for rule in prepared_rules
    }

    past = rules_by_key["VERB.PAST.1SG"]

    assert {"verb", "past", "1sg"} <= set(past.concept_tags)

    assert past.doc["allomorphs"] == [
        {
            "if": "#V",
            "ipa": "ⁿd",
            "position": "prefix",
        },
        {
            "else": True,
            "ipa": "ⁿdi",
            "position": "prefix",
        },
    ]

    collision = rules_by_key["COLLISION.ᵐba"]

    assert collision.doc["ipa"] == "ᵐba"
    assert "VERB.FUTURE" in collision.doc["affix_rules"]

    assert any(
        "should" in description
        for description in collision.doc["lexemes"]
    )


@contextmanager
def borrowed_connection(conn):
    """Supply the current test connection to the grammar service."""

    yield conn


@pytest.fixture
def grammar_database(monkeypatch, prepared_rules):
    """Use the existing database settings and roll back test changes."""

    conn = connect()

    try:
        # Keep setup and lookups inside one uncommitted transaction.
        conn.autocommit = False

        lang_id = upsert_lang(
            conn,
            "yopowi",
            "Yopowi",
        )

        # Start from the parser's rules only: team conventions (SCRUM-122)
        # survive load_grammar, so remove them here (rolled back below).
        with conn.cursor() as cursor:
            cursor.execute(
                "DELETE FROM grammar_rule WHERE lang_id = %s AND kind = 'convention'",
                (lang_id,),
            )

        load_grammar(
            conn,
            lang_id,
            prepared_rules,
        )

        # Service calls must see this transaction's prepared grammar.
        monkeypatch.setattr(
            grammar_service,
            "grammar_connection",
            lambda: borrowed_connection(conn),
        )

        yield conn, lang_id

    finally:
        # Restore the stored data when the test finishes.
        conn.rollback()
        conn.close()


def grammar_snapshot(conn, lang_id):
    """Read rule values and row locations to detect changes."""

    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                g.*,
                g.ctid::text AS physical_row
            FROM grammar_rule AS g
            WHERE g.lang_id = %s
            ORDER BY g.rule_key
            """,
            (lang_id,),
        )

        return cursor.fetchall()


@pytest.mark.integration
def test_stored_rule_counts(grammar_database):
    """Verify all 68 rules and their categories in Postgres."""

    conn, lang_id = grammar_database

    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT kind, count(*)
            FROM grammar_rule
            WHERE lang_id = %s
            GROUP BY kind
            """,
            (lang_id,),
        )

        counts = dict(cursor.fetchall())

    assert counts == EXPECTED_KINDS
    assert sum(counts.values()) == 68


@pytest.mark.integration
def test_second_load_changes_nothing(
    grammar_database,
    prepared_rules,
):
    """Loading the same rules again must leave stored rows unchanged."""

    conn, lang_id = grammar_database

    before = grammar_snapshot(
        conn,
        lang_id,
    )

    count = load_grammar(
        conn,
        lang_id,
        prepared_rules,
    )

    after = grammar_snapshot(
        conn,
        lang_id,
    )

    assert count == 68
    assert after == before

    # ctid changes on an UPDATE, even if the field values stay equal.
    # Including it verifies that identical rules were left untouched.


@pytest.mark.integration
def test_get_grammar_rules(grammar_database):
    """Check the exact tag lookup required by the backlog."""

    rules = grammar_service.get_grammar_rules(
        ["verb", "past", "1sg"],
        "yopowi",
    )

    assert [
        rule.rule_key
        for rule in rules
    ] == ["VERB.PAST.1SG"]


@pytest.mark.integration
def test_get_morphology_info(grammar_database):
    """Check the future rule and collision required by the backlog."""

    result = grammar_service.get_morphology_info(
        "ᵐba",
        "yopowi",
    )

    assert [
        rule.rule_key
        for rule in result["rules"]
    ] == ["VERB.FUTURE"]

    assert [
        rule.rule_key
        for rule in result["collisions"]
    ] == ["COLLISION.ᵐba"]


@pytest.mark.integration
def test_get_all_rules(grammar_database):
    """The complete lookup must return the expected 68 rules."""

    rules = grammar_service.get_all_rules("yopowi")

    assert len(rules) == 68

    assert Counter(
        rule.kind for rule in rules
    ) == EXPECTED_KINDS


@pytest.mark.integration
def test_get_rules_by_kind(grammar_database):
    """Each category lookup must return only its requested kind."""

    for kind, expected_count in EXPECTED_KINDS.items():
        rules = grammar_service.get_rules_by_kind(
            kind,
            "yopowi",
        )

        assert len(rules) == expected_count
        assert all(rule.kind == kind for rule in rules)


@pytest.mark.integration
def test_lookups_read_current_database(grammar_database):
    """Another lookup must see database changes without a cache."""

    conn, lang_id = grammar_database

    before = grammar_service.get_grammar_rules(
        ["verb", "past", "1sg"],
        "yopowi",
    )

    assert [
        rule.rule_key
        for rule in before
    ] == ["VERB.PAST.1SG"]

    with conn.cursor() as cursor:
        cursor.execute(
            """
            DELETE FROM grammar_rule
            WHERE lang_id = %s
              AND rule_key = %s
            """,
            (lang_id, "VERB.PAST.1SG"),
        )

    # A cached result would incorrectly return the deleted rule.
    after = grammar_service.get_grammar_rules(
        ["verb", "past", "1sg"],
        "yopowi",
    )

    assert after == []

    # The fixture rolls back this deletion after the test.