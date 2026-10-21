"""Tests for app.ingestion: idempotent, language-agnostic build-time ingestion."""


def test_run_ingestion_is_idempotent() -> None:
    """TODO: assert running ingestion twice against the same source produces no duplicates."""
    pass  # TODO: implement


def test_ingestion_is_language_agnostic() -> None:
    """TODO: assert ingestion functions take a language parameter, not hard-coded values."""
    pass  # TODO: implement


# ------------------------------------------------- parse_dictionary helpers
from app.ingestion.parse_dictionary import normalize_gloss, split_senses


def test_split_senses_on_top_level_semicolons() -> None:
    assert split_senses("affect; influence; persuade") == ["affect", "influence", "persuade"]


def test_split_senses_keeps_semicolons_inside_parentheses() -> None:
    assert split_senses("station (railroad; bus)") == ["station (railroad; bus)"]
    assert split_senses("keep (save; retain); save") == ["keep (save; retain)", "save"]


def test_split_senses_drops_empty_items() -> None:
    assert split_senses(" water ;; rain; ") == ["water", "rain"]


def test_normalize_gloss() -> None:
    assert normalize_gloss("button (pushbutton)") == ("button", "pushbutton")
    assert normalize_gloss("Have") == ("have", None)
    assert normalize_gloss("child (young  human) (kid)") == ("child", "young  human; kid")
