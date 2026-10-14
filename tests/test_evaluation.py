"""Phase 3: evaluation metrics (build plan section 8.6)."""

import json
from pathlib import Path

import pytest

from evaluation.held_out_accuracy import e2_correct, sample_e2_lexemes
from evaluation.metrics import english_leak, lemma_f1, normalize_for_rt, percentile, rt_score, summarize_rt
from evaluation.validity import yv_rate

ROOT = Path(__file__).resolve().parents[1] / "evaluation" / "test_sentences"


@pytest.mark.unit
def test_normalize_drops_articles_punctuation_and_lemmatizes():
    assert normalize_for_rt("The dogs ran to a house!") == ["dog", "run", "to", "house"]


@pytest.mark.unit
def test_rt_score():
    assert rt_score("I eat apples.", "I eat apples.") == 1.0
    assert rt_score("I eat apples.", "Apples I eat") == 1.0
    assert 0.0 < rt_score("I eat apples.", "I eat bread.") < 1.0
    assert rt_score("I eat apples.", "") == 0.0


@pytest.mark.unit
def test_lemma_f1():
    assert lemma_f1("I eat apples.", "I eat apples.") == 1.0
    assert lemma_f1("I eat apples.", "I eat bread.") == pytest.approx(2 / 3)
    assert lemma_f1("I eat.", "") == 0.0


@pytest.mark.unit
def test_percentile_and_summary():
    assert percentile([10, 20, 30, 40], 50) == 25
    assert percentile([100], 95) == 100
    summary = summarize_rt([1.0, 0.9, 0.5, 0.7], threshold=0.8)
    assert summary == {"mean": 0.775, "median": 0.8, "pass_rate": 0.5, "n": 4, "threshold": 0.8}


@pytest.mark.unit
def test_yv_rate(registry, grammar):
    assert yv_rate("kid khipkhe nong", registry, grammar) == 1.0
    assert yv_rate("kid zzqx", registry, grammar) == 0.5
    assert yv_rate("", registry, grammar) == 0.0


@pytest.mark.unit
def test_e2_sample_is_deterministic_and_single_sense(registry):
    first = sample_e2_lexemes(registry, n=200, seed=4160)
    assert first == sample_e2_lexemes(registry, n=200, seed=4160)
    assert len(first) == 200
    assert all(lx.sense_count == 1 and lx.pos_code in ("n", "v") for lx in first)


@pytest.mark.unit
def test_e2_correct_accepts_any_lexeme_sharing_the_gloss(registry):
    [khipkhe] = registry.lexicon.by_spelling["khipkhe"]
    assert e2_correct("khipkhe", khipkhe, registry)
    assert e2_correct("Kult.", khipkhe, registry)  # kult also glosses 'eat'
    assert not e2_correct("nong", khipkhe, registry)


@pytest.mark.unit
def test_reference_sentences_file(registry):
    data = json.loads((ROOT / "reference_sentences.json").read_text())
    assert data["status"] == "draft - team review required"
    sentences = data["sentences"]
    assert len(sentences) == 40
    assert len({s["id"] for s in sentences}) == 40
    assert all(set(s) >= {"id", "english", "features", "notes"} for s in sentences)


@pytest.mark.unit
def test_oov_probe_file(registry):
    data = json.loads((ROOT / "oov_probes.json").read_text())
    assert data["status"].startswith("draft")
    probes = data["probes"]
    assert len(probes) == 30
    for probe in probes:
        assert probe["probe"] not in registry.lexicon.by_gloss, probe
        assert probe["expected"] in registry.lexicon.by_gloss, probe


@pytest.mark.unit
def test_english_leak_detects_bracketed_english():
    assert english_leak("lus [drink] [water]")
    assert not english_leak("kid khipkhe ngahki")


@pytest.mark.unit
def test_threshold_choice_rejects_every_negative():
    from evaluation.threshold_probe import choose_threshold

    # Phase 3 method: the lowest 2-decimal cutoff above every negative's top similarity, and how many correct matches survive.
    result = choose_threshold(correct=[0.74, 0.80, 0.85, 0.91], negatives=[0.749, 0.799, 0.70])
    assert result == {"threshold": 0.80, "kept": 3, "correct": 4, "max_negative": 0.799}
    assert choose_threshold(correct=[0.9], negatives=[0.8])["threshold"] == 0.81
    assert choose_threshold(correct=[0.9], negatives=[])["threshold"] == 0.0


@pytest.mark.unit
def test_summary_table_names_the_configured_language():
    from evaluation.run_eval import summary_table

    results = {"lang_name": "Klingon", "rt": {"summary": {"mean": 0.9, "median": 1.0, "pass_rate": 0.8, "threshold": 0.8, "n": 2},
                                             "f1_mean": 0.9, "yv_mean": 0.95},
               "latency": {"total_ms": {"p50": 1, "p95": 2}}}
    table = summary_table(results)
    assert "Klingon validity rate" in table and "Yopowi" not in table
