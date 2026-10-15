"""Gold-set evaluation: scoring against known answers, and the whole-context (no retrieval) baseline."""

import json
import re
from pathlib import Path

import pytest

from evaluation.gold_eval import (
    FullContextTranslator, dictionary_text, english_index, english_scores, full_context_messages, load_gold, normalize_target,
    run_gold, summary_table, target_scores,
)
from tests.fakes import FakeLLM

GOLD = Path(__file__).resolve().parents[1] / "evaluation" / "test_sentences" / "gold_sentences.json"


def reply(text):
    return json.dumps({"translation": text, "notes": ""})


@pytest.mark.unit
def test_gold_file_has_25_pairs_with_both_sides():
    pairs = load_gold(GOLD)
    assert len(pairs) == 25
    assert len({p["id"] for p in pairs}) == 25
    assert pairs[0] == {"id": "gs-001", "yopowi": "Kid chakhipkhe ngahki.", "english": "I eat bread."}
    assert all(p["yopowi"] and p["english"] for p in pairs)


@pytest.mark.unit
def test_normalize_target_ignores_case_punctuation_and_hyphens():
    assert normalize_target("Kid cha-khipkhe ngahki.") == ["kid", "chakhipkhe", "ngahki"]
    assert normalize_target("Lus mba ndakhipkhe ngahki?") == ["lus", "mba", "ndakhipkhe", "ngahki"]
    assert normalize_target("") == []


@pytest.mark.unit
def test_target_scores():
    exact = target_scores("Kid chakhipkhe ngahki.", "kid cha-khipkhe ngahki")
    assert exact == {"exact": True, "char": 1.0, "word_f1": 1.0}
    near = target_scores("Kid chakhipkhe ngahki.", "kid ndikhipkhe ngahki")
    assert near["exact"] is False
    assert near["word_f1"] == pytest.approx(2 / 3, abs=1e-3)
    assert 0.5 < near["char"] < 1.0
    # word order matters in the target language: same words, other order is not exact
    swapped = target_scores("Kid chakhipkhe ngahki.", "ngahki kid chakhipkhe")
    assert swapped["exact"] is False and swapped["word_f1"] == 1.0 and swapped["char"] < 1.0
    assert target_scores("Kid.", "") == {"exact": False, "char": 0.0, "word_f1": 0.0}


@pytest.mark.unit
def test_english_scores():
    assert english_scores("I ate the bread.", "I ate bread") == {"exact": True, "fuzzy": 1.0, "f1": 1.0}
    other = english_scores("I ate the bread.", "I ate meat.")
    assert other["exact"] is False and other["fuzzy"] < 1.0


@pytest.mark.unit
def test_dictionary_text_lists_every_word_once(registry):
    text = dictionary_text(registry)
    lines = text.splitlines()
    assert len(lines) == registry.counts["lexeme"]
    assert any(line.startswith("ngahki ") and "bread" in line for line in lines)
    assert not re.search(r"\s/[^/\s]+/", text)  # spelling only, no "/IPA/", to save context


@pytest.mark.unit
def test_english_index_is_sorted_by_english_meaning(registry):
    """English -> target needs an English-first index: with the target-first list the model could not find 'eat' in 27K tokens."""
    lines = english_index(registry).splitlines()
    assert "bread: ngahki" in lines
    assert "eat: khipkhe" in lines and "eat: kult" in lines
    assert lines.index("eat: khipkhe") < lines.index("eat: kult")  # most specific word first, as in retrieval
    keys = [line.split(": ")[0].lower() for line in lines]
    assert keys == sorted(keys)
    assert len(lines) == registry.counts["sense"]


@pytest.mark.unit
def test_full_context_messages_put_the_sentence_last(registry, grammar):
    dictionary = dictionary_text(registry)
    grammar_text = grammar.render(list(grammar.rules.values()))
    for direction, source in (("en_to_target", "I eat bread."), ("target_to_en", "Kid chakhipkhe ngahki.")):
        messages = full_context_messages(direction, source, registry.name, dictionary, grammar_text)
        system, human = messages[0].content, messages[-1].content
        assert grammar_text in system and dictionary in system  # same prefix every call (prompt cache)
        assert source in human and dictionary not in human
    with pytest.raises(ValueError):
        full_context_messages("sideways", "x", registry.name, dictionary, grammar_text)


@pytest.mark.unit
def test_full_context_translator_sends_whole_dictionary_and_grammar(registry, grammar):
    llm = FakeLLM([reply("kid chakhipkhe ngahki")])
    translator = FullContextTranslator(llm, registry, grammar)
    out = translator.translate("I eat bread.", "en_to_target")
    assert out["translation"] == "kid chakhipkhe ngahki" and out["attempts"] == 1
    system = llm.prompts[0][0].content
    assert system.count("\n") > registry.counts["sense"]
    assert "\nbread: ngahki\n" in system  # English -> target: English-first index
    translator.translate("Kid chakhipkhe ngahki.", "target_to_en")
    assert "\nngahki (noun): bread\n" in llm.prompts[1][0].content  # target -> English: target-first dictionary
    assert "llm_ms" in out["timings"]


@pytest.mark.unit
def test_run_gold_scores_both_directions_and_keeps_going_after_errors(registry, grammar):
    pairs = load_gold(GOLD)[:2]

    class Translator:
        def translate(self, text, direction):
            if text == "I ate the bread.":
                raise RuntimeError("boom")
            out = {"en_to_target": "kid chakhipkhe ngahki", "target_to_en": "I eat bread."}[direction]
            return {"translation": out, "attempts": 1, "timings": {"total_ms": 5}, "tokens_in": 10, "tokens_out": 2}

    results = run_gold(Translator(), pairs, registry, grammar)
    to_target, to_english = results["en_to_target"], results["target_to_en"]
    assert to_target["rows"][0]["exact"] is True
    assert to_target["rows"][1]["error"].startswith("RuntimeError") and to_target["rows"][1]["exact"] is False
    assert to_target["summary"]["exact_rate"] == 0.5
    assert to_target["summary"]["yv_mean"] == pytest.approx(0.5)  # the error row counts as 0
    assert to_english["rows"][0]["exact"] is True
    assert to_english["summary"]["n"] == 2
    table = summary_table({"tag": "t", "mode": "full", "context": 38447, "model": "m", **results})
    assert "| EN→YO" in table and "| YO→EN" in table
