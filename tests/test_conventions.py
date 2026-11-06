"""Tests for SCRUM-122: team grammar conventions loaded as grammar rules."""

import json
import re
from pathlib import Path

import pytest

from app.ingestion.load import load_grammar
from app.ingestion.load_conventions import DEFAULT_FILE, load_conventions, read_conventions
from app.prompting import builder
from app.services import grammar_service
from tests.test_grammar_ingestion import grammar_database, grammar_snapshot, prepared_rules  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
KEYS = {"CONV.POSS.ORDER", "CONV.FUTURE.PERSON", "CONV.BE.PREDICATIVE_ADJ", "CONV.VERB.PREFIX_ORDER"}
DOC_FIELDS = {"rule", "examples", "rationale", "decided_by", "decided_on", "source"}


def test_file_has_the_four_conventions_with_every_field():
    lang, rules = read_conventions(DEFAULT_FILE)

    assert lang == "yopowi"
    assert {rule.rule_key for rule in rules} == KEYS
    for rule in rules:
        assert rule.kind == "convention"
        assert "convention" in rule.concept_tags
        assert DOC_FIELDS <= rule.doc.keys()
        assert rule.doc["source"] == "team"
        assert rule.doc["examples"] and all(set(e) == {"en", "yo"} for e in rule.doc["examples"])


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W\d_]+", text.lower())


def test_no_example_comes_from_the_test_set():
    """No example's yo may equal, or appear word-for-word in, the yo of gs-001..gs-025."""
    test_set = json.loads((ROOT / "data/gold_set.json").read_text(encoding="utf-8"))["sentences"][:25]
    gold = {s["id"]: _words(s["yo"]) for s in test_set}
    leaks = []
    for rule in read_conventions(DEFAULT_FILE)[1]:
        for example in rule.doc["examples"]:
            words, n = _words(example["yo"]), len(_words(example["yo"]))
            leaks += [(rule.rule_key, example["yo"], gid) for gid, g in gold.items()
                      if any(g[i:i + n] == words for i in range(len(g) - n + 1))]

    assert leaks == []


@pytest.mark.integration
def test_second_convention_load_changes_nothing(grammar_database):
    conn, lang_id = grammar_database
    rules = read_conventions(DEFAULT_FILE)[1]
    load_conventions(conn, lang_id, rules)
    before = grammar_snapshot(conn, lang_id)

    assert load_conventions(conn, lang_id, rules) == 4
    assert grammar_snapshot(conn, lang_id) == before  # ctid included: no row was rewritten


@pytest.mark.integration
def test_grammar_reload_keeps_the_conventions(grammar_database, prepared_rules):
    conn, lang_id = grammar_database
    load_conventions(conn, lang_id, read_conventions(DEFAULT_FILE)[1])

    load_grammar(conn, lang_id, prepared_rules)

    assert {rule.rule_key for rule in grammar_service.get_rules_by_kind("convention", "yopowi")} == KEYS
    assert len(grammar_service.get_all_rules("yopowi")) == 68 + 4


@pytest.mark.integration
def test_rag_prompt_contains_the_possessive_and_future_conventions(grammar_database, monkeypatch):
    conn, lang_id = grammar_database
    load_conventions(conn, lang_id, read_conventions(DEFAULT_FILE)[1])
    monkeypatch.setenv("PROMPT_GRAMMAR_FORMAT", "text")
    # Same rule selection as app.controller.router.gather.
    rules = grammar_service.get_rules_except_kind("collision", "yopowi")

    prompt = builder.build_prompt("My mother will buy an umbrella.", "en_to_target", "rag", "yopowi",
                                  words=[], rules=rules).messages[1].content

    lines = prompt.splitlines()
    assert any(line.startswith("CONV.POSS.ORDER: The possessive word goes after the noun") for line in lines)
    assert any(line.startswith("CONV.FUTURE.PERSON: For the future, put mba before the verb") for line in lines)
