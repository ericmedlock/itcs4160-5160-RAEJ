"""Tests for chrF++ (SCRUM-157): evaluation.chrf and evaluation.rescore_chrf. No LLM, no database."""

import json

import pytest

from evaluation import chrf, rescore_chrf

GOLD = "Al kigch mba gelub akhu ngolt khablodi chu."


def test_identical_hypothesis_and_reference_score_100():
    assert chrf.sentence(GOLD, GOLD) == 100
    # Same normalization as word F1: case and trailing punctuation don't count.
    assert chrf.sentence("al kigch mba gelub akhu ngolt khablodi chu", GOLD) == 100


def test_one_letter_affix_difference_scores_between_0_and_100():
    score = chrf.sentence("Al kigch mba nelub akhu ngolt khablodi chu.", GOLD)  # ge- -> ne-
    assert 0 < score < 100


def test_failed_or_empty_output_scores_0_and_stays_in_the_corpus():
    assert chrf.sentence(None, GOLD) == 0 and chrf.sentence("", GOLD) == 0
    s = chrf.summary([(1, GOLD, GOLD), (1, None, "Ni imba gakhku yald."), (2, GOLD, GOLD), (2, GOLD, "Ni imba.")])
    assert [r["run"] for r in s["chrf_runs"]] == [1, 2]
    assert 0 < s["chrf_runs"][0]["chrf"] < 100  # the failed call pulls run 1 down; it is not dropped
    assert s["chrf_min"] == s["chrf_runs"][0]["chrf"] and s["chrf_max"] >= s["chrf_min"]


def _saved(tmp_path, word_f1=1.0):
    calls = [{"id": "gs-001", "en": "My mother will buy.", "gold": GOLD, "run": run, "output": out,
              "fallback_code": None if out else "llm_unavailable", "word_f1": 1.0 if out else 0.0,
              "exact": bool(out)} for run, out in ((1, GOLD), (2, None))]
    results = {"tag": "old", "started_at": "2026-11-15T00:00:00+00:00", "lang": "yopowi", "gold_set": "g.json",
               "sentences": 1, "runs": 2, "prompt_versions": ["v1"], "grammar_format": "text",
               "models": [{"provider": "lmstudio", "model": "m", "temperature": 0.0}],
               "similarity_threshold": "0.69", "fact_translation_ids": [1, 2], "gold_word_validity": 1.0,
               "groups": [{"provider": "lmstudio", "model": "m", "temperature": 0.0, "prompt_version": "v1",
                           "template_hash": "abc", "calls": calls,
                           "summary": {"word_f1": word_f1, "exact_match": 0.5, "fallbacks": 1,
                                       "latency_p50_ms": 1000, "latency_p95_ms": 1200}}]}
    path = tmp_path / "old.json"
    path.write_text(json.dumps(results), encoding="utf-8")
    return path


def test_rescore_writes_new_files_and_leaves_the_input_alone(tmp_path):
    path = _saved(tmp_path, word_f1=0.5)
    before = path.read_text(encoding="utf-8")
    results = rescore_chrf.rescore(path, "new", tmp_path)

    assert path.read_text(encoding="utf-8") == before
    assert (tmp_path / "new.json").exists() and (tmp_path / "new_sentences.csv").exists()
    s = results["groups"][0]["summary"]
    assert [r["chrf"] for r in s["chrf_runs"]] == [100, 0]
    assert [c["chrf"] for c in results["groups"][0]["calls"]] == [100, 0]


def test_rescore_stops_when_stored_metrics_do_not_match(tmp_path):
    path = _saved(tmp_path, word_f1=1.0)  # the stored mean is wrong: it should be 0.5
    with pytest.raises(SystemExit, match="word_f1"):
        rescore_chrf.rescore(path, "new", tmp_path)
    assert not (tmp_path / "new.json").exists()


def test_rescore_refuses_to_overwrite(tmp_path):
    path = _saved(tmp_path, word_f1=0.5)
    with pytest.raises(SystemExit, match="must differ"):
        rescore_chrf.rescore(path, "old", tmp_path)
    (tmp_path / "new.md").write_text("x", encoding="utf-8")
    with pytest.raises(SystemExit, match="new.md"):
        rescore_chrf.rescore(path, "new", tmp_path)


def test_report_cell_shows_the_range_or_identical_runs():
    differ = {"temperature": 0.6, "summary": {"chrf_mean": 55.0, "chrf_min": 50.0, "chrf_max": 60.0,
                                              "chrf_runs": [{}, {}]}}
    same = {"temperature": 0.0, "summary": {"chrf_mean": 55.83, "chrf_min": 55.83, "chrf_max": 55.83,
                                            "chrf_runs": [{}, {}, {}]}}
    row = chrf.table_row([differ, same], 25, 1)
    assert row == ("| chrF++ mean (min–max across runs), preliminary: n=25, one constructed language, one model "
                   "| 55.00 (50.00–60.00) | 55.83 (identical across 3 runs, temperature 0) |")


def test_rescore_adds_order_only(tmp_path):
    """SCRUM-158: the rescore tool scores order_only with the same metrics functions as run_eval."""
    path = _saved(tmp_path, word_f1=0.5)
    results = json.loads(path.read_text(encoding="utf-8"))
    results["groups"][0]["calls"][1]["output"] = "khablodi chu Al kigch mba gelub akhu ngolt"  # reordered gold
    results["groups"][0]["summary"].update(word_f1=1.0, fallbacks=0)
    path.write_text(json.dumps(results), encoding="utf-8")

    results = rescore_chrf.rescore(path, "new", tmp_path)
    assert [c["order_only"] for c in results["groups"][0]["calls"]] == [False, True]
    md = (tmp_path / "new.md").read_text(encoding="utf-8")
    assert ("| Correct words, order differs (not a validity judgement), preliminary | 1 / 2 (1 of 1 sentences) |"
            in md)
