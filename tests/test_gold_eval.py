"""Gold-set evaluation: scoring against known answers, and the whole-context (no retrieval) baseline."""

import json
import re
from pathlib import Path

import pytest

from evaluation.gold_eval import (
    FullContextTranslator, dictionary_text, english_index, english_scores, full_context_messages, load_gold, normalize_target,
    run_gold, summary_table, target_scores,
)
from evaluation import gold_eval as ge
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
def test_dictionary_text_lists_every_word_once_sorted_by_spelling(registry):
    text = dictionary_text(registry)
    lines = text.splitlines()
    assert len(lines) == registry.counts["lexeme"]
    assert any(line.startswith("ngahki ") and "bread" in line for line in lines)
    assert not re.search(r"\s/[^/\s]+/", text)  # spelling only, no "/IPA/", to save context
    keys = [line.split(" (")[0].lower() for line in lines]
    assert keys == sorted(keys)  # A-Z, so a stem can be found by scanning to it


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
def test_affix_table_lists_every_affix_form_and_particle(grammar):
    lines = ge.affix_table(grammar).splitlines()
    assert len(lines) == len(grammar.affix_forms)
    assert any(line.startswith("cha- ") and "VERB.PRESENT.1SG" in line for line in lines)
    assert any(line.startswith("-isk ") and "DER.ADVERB" in line for line in lines)
    assert any(line.startswith("-sk ") and "DER.ADVERB" in line and "ends with a vowel" in line for line in lines)
    assert any(line.startswith("mba ") and "VERB.FUTURE" in line and "separate word" in line for line in lines)
    assert not any("ʧ" in line.split()[0] for line in lines)  # spelling, not IPA


@pytest.mark.unit
def test_full_context_grammar_leaves_out_affix_rules(grammar):
    text = ge.full_context_grammar(grammar)
    affixes = [r for r in grammar.rules.values() if r.kind in ("affix", "particle")]
    assert affixes and not any(grammar.render_one(r) in text for r in affixes)  # these are in the affix table
    kept = [r for r in grammar.rules.values() if r.kind not in ("affix", "particle")]
    assert kept and all(grammar.render_one(r) in text for r in kept)


@pytest.mark.unit
@pytest.mark.parametrize("direction,source,other", [("en_to_target", "I eat bread.", "We ate fish."),
                                                    ("target_to_en", "Kid chakhipkhe ngahki.", "Ni ngekhipkhe golch.")])
def test_full_context_prompt_v2_puts_the_sentence_last(registry, grammar, direction, source, other):
    data = {"en_to_target": english_index(registry), "target_to_en": dictionary_text(registry)}[direction]
    affixes, grammar_text = ge.affix_table(grammar), ge.full_context_grammar(grammar)
    one = full_context_messages(direction, source, registry.name, data, grammar_text, affixes)
    two = full_context_messages(direction, other, registry.name, data, grammar_text, affixes)
    assert one[0].content == two[0].content  # one system message for every call
    human = one[1].content
    assert data in human and affixes in human and grammar_text in one[0].content + human
    assert human.rstrip().endswith(source)  # the sentence is the last thing the model reads
    assert human.index(data) < human.rindex(source)
    shared = human[: human.rindex(source)]
    assert two[1].content.startswith(shared.rsplit("\n", 2)[0])  # same prefix on every call (Ollama reuses its KV cache)
    assert "at most twice" in one[0].content  # stop searching instead of looping until num_predict
    assert "comes with its possible analyses" not in one[0].content  # v1 promised analyses that whole-context mode lacks


@pytest.mark.unit
def test_full_context_prompt_has_its_own_version(registry, grammar):
    from app.controller.translator import PROMPT_VERSION, TEMPLATE_HASH

    assert ge.FULL_PROMPT_VERSION != PROMPT_VERSION and ge.FULL_TEMPLATE_HASH != TEMPLATE_HASH
    with pytest.raises(ValueError):
        full_context_messages("sideways", "x", registry.name, "", "", "")


@pytest.mark.unit
def test_full_context_translator_sends_whole_dictionary_affixes_and_rules(registry, grammar):
    llm = FakeLLM([reply("kid chakhipkhe ngahki")])
    translator = FullContextTranslator(llm, registry, grammar)
    out = translator.translate("I eat bread.", "en_to_target")
    assert out["translation"] == "kid chakhipkhe ngahki" and out["attempts"] == 1
    prompt = llm.prompts[0][0].content + llm.prompts[0][1].content
    assert english_index(registry) in prompt and ge.affix_table(grammar) in prompt and ge.full_context_grammar(grammar) in prompt
    assert "llm_ms" in out["timings"]


@pytest.mark.unit
def test_fact_logger_records_the_prompt_version_of_each_mode(registry):
    from app.controller.translator import PROMPT_VERSION

    seen = []

    class Conn:
        def close(self):
            pass

    import app.analytics as analytics
    original = analytics.log_translation
    analytics.log_translation = lambda conn, **kw: seen.append(kw["prompt_version"])
    try:
        row = {"source": "s", "output": "o", "id": "gs-001", "gold": "g", "exact": True, "char": 1.0, "status": "OK"}
        for mode in ("rag", "full"):
            ge.make_fact_logger(Conn, registry, FakeLLM([]), 1, mode)("en_to_target", row)
    finally:
        analytics.log_translation = original
    assert seen == [PROMPT_VERSION, ge.FULL_PROMPT_VERSION]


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
    assert to_target["rows"][0]["status"] == "OK" and to_target["rows"][1]["status"] == "ERROR"


@pytest.mark.unit
def test_run_gold_records_overflow_and_exhaustion_statuses_and_logs_every_row(registry, grammar):
    from app.llm.ollama_native import ContextOverflowError, ReasoningExhaustedError

    pairs = load_gold(GOLD)[:2]

    class Translator:
        calls = []

        def translate(self, text, direction):
            if direction == "target_to_en":
                raise ReasoningExhaustedError("REASONING_EXHAUSTED: empty content")
            raise ContextOverflowError("CONTEXT_OVERFLOW: 50000 + 8192 > 49152")

    logged = []
    results = run_gold(Translator(), pairs, registry, grammar, log=lambda direction, row: logged.append((direction, row["id"], row["status"])))
    assert [r["status"] for r in results["en_to_target"]["rows"]] == ["CONTEXT_OVERFLOW"] * 2
    assert [r["status"] for r in results["target_to_en"]["rows"]] == ["REASONING_EXHAUSTED"] * 2
    assert results["en_to_target"]["summary"]["statuses"] == {"CONTEXT_OVERFLOW": 2}
    assert logged == [("en_to_target", "gs-001", "CONTEXT_OVERFLOW"), ("en_to_target", "gs-002", "CONTEXT_OVERFLOW"),
                      ("target_to_en", "gs-001", "REASONING_EXHAUSTED"), ("target_to_en", "gs-002", "REASONING_EXHAUSTED")]


@pytest.mark.unit
def test_run_gold_keeps_per_call_stats_from_the_llm(registry, grammar):
    pairs = load_gold(GOLD)[:1]

    class Translator:
        def __init__(self):
            self.llm = type("L", (), {"calls": []})()

        def translate(self, text, direction):
            self.llm.calls.append({"prompt_tokens": 7, "status": "OK"})
            return {"translation": "x", "attempts": 1, "timings": {"total_ms": 1}, "tokens_in": 7, "tokens_out": 1}

    results = run_gold(Translator(), pairs, registry, grammar)
    assert results["en_to_target"]["rows"][0]["calls"] == [{"prompt_tokens": 7, "status": "OK"}]


# ---------------------------------------------------------------- model / think overrides
def test_native_config_overrides_only_model_and_think():
    from evaluation.gold_config import RUN_CONFIG

    cfg = ge.native_config(RUN_CONFIG, model="qwen3.6:35b-a3b", think="true")
    assert cfg["model"] == "qwen3.6:35b-a3b"
    assert cfg["think"] is True
    assert {k: v for k, v in cfg.items() if k not in ("model", "think")} == {
        k: v for k, v in RUN_CONFIG.items() if k not in ("model", "think")}
    assert RUN_CONFIG["model"] == "gpt-oss:20b"  # the shared block is not mutated


def test_native_config_think_values():
    from evaluation.gold_config import RUN_CONFIG

    assert ge.native_config(RUN_CONFIG, think="false")["think"] is False
    assert ge.native_config(RUN_CONFIG, think="high")["think"] == "high"
    assert ge.native_config(RUN_CONFIG) == RUN_CONFIG


def test_native_config_overrides_num_ctx_and_sampling_options():
    from evaluation.gold_config import RUN_CONFIG

    cfg = ge.native_config(RUN_CONFIG, num_ctx=8192, options={"top_p": 0.95, "top_k": 20})
    assert cfg["options"]["num_ctx"] == 8192
    assert cfg["options"]["top_p"] == 0.95 and cfg["options"]["top_k"] == 20
    assert cfg["options"]["seed"] == RUN_CONFIG["options"]["seed"]
    assert RUN_CONFIG["options"]["num_ctx"] == 49152 and "top_k" not in RUN_CONFIG["options"]


def test_parse_option_values():
    assert ge.parse_options(["top_k=20", "top_p=0.95", "presence_penalty=1.5", "stop=x"]) == {
        "top_k": 20, "top_p": 0.95, "presence_penalty": 1.5, "stop": "x"}
    assert ge.parse_options(None) == {}


def test_english_exact_ignores_curly_vs_straight_quotes():
    assert ge.english_scores("The teacher’s book is new.", "The teacher's book is new.")["exact"] is True
    assert ge.english_scores("“Yes,” she said.", '"Yes," she said.')["exact"] is True
    assert ge.english_scores("The teacher’s book is new.", "The teacher's book is old.")["exact"] is False
