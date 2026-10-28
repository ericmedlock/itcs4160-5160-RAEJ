import os
from pathlib import Path

import pytest
import psycopg2

from db.init_db import init_db
from app.ingestion import run_ingestion as runner
from app.ingestion.parse_dictionary import (
    split_senses,
    normalize_gloss,
    parse_recipe,
    parse_dictionary_source,
    choose_derivation_recipe,
)
from app.services.dictionary_service import (
    lookup_by_spelling,
    lookup_by_gloss,
    get_derivation,
)


ROOT = Path(__file__).resolve().parents[1]
DICTIONARY = ROOT / "data/conlang/YopowiDictionary.csv"
VULGAR = ROOT / "data/conlang/Yopowi.vulgar"


def test_split_senses():
    assert split_senses("station (railroad; bus)") == [
        "station (railroad; bus)"
    ]
    assert split_senses("keep (save; retain); save") == [
        "keep (save; retain)", "save"
    ]
    assert split_senses("affect; influence; persuade") == [
        "affect", "influence", "persuade"
    ]


def test_normalize_gloss():
    assert normalize_gloss("button (pushbutton)") == (
        "button", "pushbutton"
    )
    assert normalize_gloss("Have") == ("have", None)


def test_dictionary_counts():
    entries = parse_dictionary_source(DICTIONARY, "yopowi")

    assert len(entries) == 3015
    assert sum(len(entry.senses) for entry in entries) == 4402

    kult = next(entry for entry in entries if entry.spelling == "kult")
    assert len(kult.senses) == 29


def test_recipe_parts():
    parts = parse_recipe("cook:v-DOER")

    assert parts[0]["base_gloss"] == "cook"
    assert parts[0]["base_pos"] == "v"
    assert parts[1]["part_kind"] == "affix"
    assert parts[1]["ref_text"] == "DOER"

    compound = parse_recipe("night middle")
    assert [part["ref_text"] for part in compound] == ["night", "middle"]

    qualified = parse_recipe("need_(require):v")
    assert qualified[0]["base_gloss"] == "need (require)"


def test_conflict_selects_only_fitting_recipe():
    def candidate(recipe, base_ipa):
        return {
            "recipe": recipe,
            "parts": [
                {
                    "part_kind": "base",
                    "ref_text": "base",
                    "base_ipa": base_ipa,
                },
                {
                    "part_kind": "affix",
                    "ref_text": "TEST",
                },
            ],
        }

    wrong = candidate("wrong-TEST", "xyz")
    right = candidate("right-TEST", "abc")
    forms = {"TEST": [{"ipa": "sk", "position": "suffix"}]}

    chosen, warnings = choose_derivation_recipe(
        "example", "abcsk", [wrong, right], forms
    )

    assert chosen is right
    assert warnings


@pytest.fixture
def loaded_database(monkeypatch):
    dsn = os.getenv("RAEJ_TEST_DSN")

    if not dsn:
        pytest.skip("Set RAEJ_TEST_DSN to a throwaway database.")

    conn = psycopg2.connect(dsn)

    try:
        init_db(conn=conn, assume_yes=True)
        # This deliberately recreates ONLY the configured test database.

        monkeypatch.setattr(
            runner, "connect", lambda: psycopg2.connect(dsn)
        )
        # Make the runner use the test database rather than normal .env.

        report = runner.run(
            "yopowi", "Yopowi", DICTIONARY, VULGAR
        )

        yield conn, report

    finally:
        conn.close()


@pytest.mark.integration
def test_ingest_counts_and_second_run(loaded_database):
    conn, report = loaded_database

    expected = {
        "vulgar_lexemes": 3015,
        "senses": 4402,
        "derived_lexemes": 347,
        "derivations": 347,
        "derivation_parts": 654,
        "num_lexemes": 19,
    }

    for name, value in expected.items():
        assert report[name] == value

    second = runner.run(
        "yopowi", "Yopowi", DICTIONARY, VULGAR
    )

    for name, value in expected.items():
        assert second[name] == value

    assert second["removed_lexemes"] == 0

    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT part_kind, count(*)
            FROM derivation_part
            GROUP BY part_kind
            """
        )
        assert dict(cursor.fetchall()) == {"base": 406, "affix": 248}

        cursor.execute(
            """
            SELECT count(*)
            FROM derivation_part
            WHERE part_kind = 'base' AND base_lexeme_id IS NULL
            """
        )
        assert cursor.fetchone()[0] == 0


@pytest.mark.integration
def test_lookup_by_spelling(loaded_database):
    conn, _ = loaded_database

    words = lookup_by_spelling("ab", lang="yopowi", conn=conn)

    assert words
    assert all(word.spelling == "ab" for word in words)


@pytest.mark.integration
def test_lookup_by_gloss(loaded_database):
    conn, _ = loaded_database

    matches = lookup_by_gloss("eat", lang="yopowi", conn=conn)

    assert {"khipkhe", "kult"} <= {
        word.spelling for word, sense in matches
    }
    assert all(sense.gloss_norm == "eat" for word, sense in matches)
    assert matches[0][0].spelling == "khipkhe"


@pytest.mark.integration
def test_get_derivation(loaded_database):
    conn, _ = loaded_database

    lawyer = lookup_by_gloss("lawyer", lang="yopowi", conn=conn)
    word = next(word for word, sense in lawyer if word.spelling == "likulch")

    recipes = get_derivation(word.lexeme_id, conn=conn)

    recipe, parts = next(
        pair for pair in recipes if pair[0].english_head == "lawyer"
    )

    assert recipe.recipe == "law-DOER"
    assert [part.ref_text for part in parts] == ["law", "DOER"]
    assert parts[0].base_lexeme_id is not None
    assert parts[1].base_lexeme_id is None


@pytest.mark.integration
def test_real_conflict_winners(loaded_database):
    conn, _ = loaded_database

    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT english_head, recipe
            FROM derivation
            WHERE english_head IN ('recently', 'spelling', 'logical')
            """
        )

        assert dict(cursor.fetchall()) == {
            "recently": "late-ADVERB",
            "spelling": "spell-PRODUCT.OF",
            "logical": "logic-RELATING.TO",
        }