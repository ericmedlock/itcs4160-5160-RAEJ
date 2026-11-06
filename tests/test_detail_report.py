"""Tests for evaluation/detail_report.py (SCRUM-114). No DB, no LLM."""

import json

import pytest

from evaluation import detail_report, metrics


def _call(sid, run, output, gold, **extra):
    total = len(metrics.tokens(metrics.UNK.sub(" ", output or "")))
    return {"id": sid, "run": run, "en": f"English {sid}", "gold": gold, "output": output,
            "word_f1": metrics.word_f1(output, gold), "exact": metrics.exact_match(output, gold),
            "person_missing": 0, "person_marked": 1, "total_words": total, "valid_words": total,
            "unk": metrics.unk_count(output), "unknown_words": [], "ipa": False, "json_first_try": True,
            "fallback_code": None, "latency_ms": 1, **extra}


GOLD = {"s-1": "Al gelub akhu.", "s-2": "Kid mba chaand."}


def _results():
    v1 = [_call("s-1", r, "al ge-lub akhu", GOLD["s-1"]) for r in (1, 2)]
    v1 += [_call("s-2", 1, "kid mba chaand [UNK:now]", GOLD["s-2"]), _call("s-2", 2, "kid mba chaand", GOLD["s-2"])]
    v2 = [_call("s-1", r, "Al gelub akhu.", GOLD["s-1"]) for r in (1, 2)]
    v2 += [_call("s-2", r, "kid mba", GOLD["s-2"]) for r in (1, 2)]
    group = lambda version, calls: {  # noqa: E731
        "provider": "lmstudio", "model": "m", "temperature": 0.0, "prompt_version": version,
        "template_hash": version * 20, "summary": {}, "calls": calls}
    return {"tag": "tiny", "story": "SCRUM-113", "started_at": "2026-11-05T00:00:00+00:00", "lang": "yopowi",
            "gold_set": "data/gold_set.json", "sentences": 2, "runs": 2, "prompt_versions": ["v1", "v2"],
            "grammar_format": "text", "models": [{"provider": "lmstudio", "model": "m", "temperature": 0.0}],
            "similarity_threshold": "0.69", "fact_translation_ids": [1, 8],
            "recall": {"k": 5, "n": 1, "rows": [{"probe": "hound", "expected": "dog", "rank": None, "top": []}]},
            "groups": [group("v1", v1), group("v2", v2)]}


CATEGORIES = {"s-1": ["future", "3sg"], "s-2": ["future"]}


def test_per_sentence_table_rows():
    report = detail_report.build(_results(), CATEGORIES)

    # s-1: v1 hyphenated "ge-lub" scores 2/3 words; v2 exact.
    # s-2: the [UNK:now] marker counts as an output word (3 of 4 match: 0.857); v2 "kid mba" 0.8.
    assert ("| s-1 | English s-1 | `Al gelub akhu.` | `al ge-lub akhu` | 0.667 | `Al gelub akhu.` | 1.000 "
            "| +0.333 | v1: H<br>v2: EX |") in report
    assert ("| s-2 | English s-2 | `Kid mba chaand.` | `kid mba chaand [UNK:now]` | 0.857 | `kid mba` | 0.800 "
            "| -0.057 | v1: U1<br>v2: — |") in report
    assert "- v2 better: 1 (s-1)" in report and "- v2 worse: 1 (s-2)" in report


def test_consistency_lists_only_the_sentence_that_differs():
    report = detail_report.build(_results(), CATEGORIES)
    section = report.split("## Consistency across runs")[1].split("## Per sentence")[0]

    assert "uses run 1" in section
    assert "- s-2\n  - run 1: `kid mba chaand [UNK:now]`\n  - run 2: `kid mba chaand`" in section
    assert "s-1" not in section  # identical in both runs
    assert "- **v2**: identical in every run." in section


def test_identical_runs_say_so():
    results = _results()
    results["groups"][0]["calls"][3]["output"] = "kid mba chaand [UNK:now]"
    report = detail_report.build(results, CATEGORIES)

    assert "gave the same output (after normalization) in all 2 runs" in report


def test_hyphen_flag_and_what_if_f1():
    assert detail_report.hyphenated("al ge-lub akhu")
    assert not detail_report.hyphenated("ge- [UNK:paint]") and not detail_report.hyphenated(None)
    assert detail_report.dehyphenated_f1(_call("s-1", 1, "al ge-lub akhu", GOLD["s-1"])) == 1.0

    report = detail_report.build(_results(), CATEGORIES)
    # v1 run 1: s-1 0.667 -> 1.0 without the hyphen, s-2 stays 0.857.
    assert "| v1 | 1 of 2 | s-1 | 0.762 | 0.929 |" in report
    assert "| v2 | 0 of 2 | none | 0.900 | 0.900 |" in report


def test_category_means_sorted_lowest_first():
    report = detail_report.build(_results(), CATEGORIES)

    # 3sg: s-1 only; future: v1 (0.667 + 0.857) / 2, v2 (1.0 + 0.8) / 2.
    assert "| 3sg | 1 | 0.667 | 1.000 |\n| future | 2 | 0.762 | 0.900 |" in report


def test_overall_mean_uses_every_run():
    report = detail_report.build(_results(), CATEGORIES)

    # v1: 0.667, 0.667 (s-1), 0.857 (s-2 run 1), 1.0 (s-2 run 2) -> 0.798; run 1 alone would be 0.762.
    assert "Mean word F1 over all runs: v1 0.798, v2 0.900." in report


def test_main_writes_the_detail_file(tmp_path):
    path = tmp_path / "tiny.json"
    path.write_text(json.dumps(_results()), encoding="utf-8")
    gold = tmp_path / "gold.json"
    gold.write_text(json.dumps({"sentences": [{"id": k, "categories": v} for k, v in CATEGORIES.items()]}))

    out = detail_report.main([str(path), "--gold", str(gold)])

    assert out == tmp_path / "tiny_detail.md"
    assert out.read_text(encoding="utf-8").startswith("# Detail report · tiny")


@pytest.mark.parametrize("content, message", [
    ({"tag": "x"}, "missing keys"),
    ({**_results(), "groups": [{"provider": "p"}]}, r"groups\[0\] is missing keys"),
    ([1, 2], "top level is not an object"),
])
def test_refuses_a_file_in_another_format(tmp_path, content, message):
    path = tmp_path / "other.json"
    path.write_text(json.dumps(content), encoding="utf-8")

    with pytest.raises(SystemExit, match=f"not a run_eval results file .*{message}"):
        detail_report.main([str(path)])


def test_refuses_a_file_that_is_not_json(tmp_path):
    path = tmp_path / "notes.json"
    path.write_text("not json", encoding="utf-8")

    with pytest.raises(SystemExit, match="not a readable JSON file"):
        detail_report.main([str(path)])
