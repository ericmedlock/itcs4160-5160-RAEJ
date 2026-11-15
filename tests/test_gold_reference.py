"""Tests for the gold reference lookup (SCRUM-137): data/gold_set.json, no database."""

import json

from app.services import gold_reference


def test_matches_english_side_ignoring_case_spaces_and_trailing_punctuation() -> None:
    gold = gold_reference.find("MY  mother will buy a blue umbrella at the market!!")

    assert gold.id == "gs-001"
    assert gold.en == "My mother will buy a blue umbrella at the market."
    assert gold.words and {"en", "yo", "gloss", "rule"} <= gold.words[0].model_dump().keys()


def test_matches_yopowi_side() -> None:
    assert gold_reference.find("al kigch mba gelub akhu ngolt khablodi chu").id == "gs-001"


def test_non_gold_sentence_is_none() -> None:
    assert gold_reference.find("today was great") is None
    assert gold_reference.find("My mother will buy a blue umbrella") is None  # a prefix is not a match


def test_missing_file_is_none_not_an_error(tmp_path) -> None:
    assert gold_reference.find("anything", path=tmp_path / "missing.json") is None


def test_reads_the_given_file(tmp_path) -> None:
    path = tmp_path / "gold.json"
    path.write_text(json.dumps({"sentences": [
        {"id": "gs-x", "en": "Hello there.", "yo": "Ha.", "words": [{"en": "hello", "yo": "ha", "gloss": "hi", "rule": []}]},
    ]}), encoding="utf-8")

    assert gold_reference.find("hello there", path=path).id == "gs-x"
