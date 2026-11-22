"""Tests for evaluation.system_eval (SCRUM-117): statistics, outcome classification, results file.

No server and no database: HTTP calls are replaced with fakes.
"""

import json

import pytest
import requests

from evaluation import system_eval as se


def test_percentile_interpolates_between_ranks() -> None:
    values = [float(v) for v in range(1, 21)]  # 1..20
    assert se.percentile(values, 50) == pytest.approx(10.5)
    assert se.percentile(values, 95) == pytest.approx(19.05)
    assert se.percentile([7.0], 95) == 7.0
    assert se.percentile([], 95) is None


def test_summarize_and_bottleneck() -> None:
    assert se.summarize([1, 2, 3]) == {"n": 3, "median": 2, "p95": 2.9}
    assert se.summarize([]) == {"n": 0, "median": None, "p95": None}
    assert se.bottleneck({"parse": 5, "retrieval": 40, "prompt": 1, "llm": 9000}) == "llm"
    assert se.bottleneck({"parse": None}) is None


@pytest.mark.parametrize("call, outcome", [
    ({"status": None, "body": None}, "crash"),
    ({"status": 500, "body": "Internal Server Error"}, "crash"),
    ({"status": 500, "body": {"detail": "Configuration error: Set LLM_MODEL"}}, "config error (500)"),
    ({"status": 503, "body": {"detail": "Database unavailable"}}, "unavailable (503)"),
    ({"status": 422, "body": {"detail": []}}, "rejected (422)"),
    ({"status": 200, "body": {"is_fallback": False}}, "translated"),
    ({"status": 200, "body": {"is_fallback": True}}, "fallback"),
])
def test_classify(call, outcome) -> None:
    assert se.classify(call) == outcome


def test_no_response_is_recorded_as_a_crash(monkeypatch) -> None:
    def refused(*args, **kwargs):
        raise requests.ConnectionError("refused")

    monkeypatch.setattr(se.requests, "post", refused)
    call = se.translate("http://app", "Hello.")

    assert call["status"] is None and call["error"] == "ConnectionError"
    assert se.classify(call) == "crash"


def test_save_replaces_sections_and_merges_robustness_cases(tmp_path) -> None:
    out = tmp_path / "sprint5" / "system_eval.json"
    se.save(out, "perf", {"calls": 1})
    se.save(out, "robustness", {"empty": {"status": 422}})
    se.save(out, "robustness", {"llm_down": {"status": 503}})
    se.save(out, "perf", {"calls": 2})

    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["perf"] == {"calls": 2}
    assert set(saved["robustness"]) == {"empty", "llm_down"}


def test_throwaway_database_is_never_the_app_database() -> None:
    assert se.throwaway_name("appdb") == "appdb_scale_tmp"


def test_input_cases_cover_the_story() -> None:
    assert set(se.INPUT_CASES) == {"empty", "long_2000", "unknown_only"}
    assert len(se.INPUT_CASES["long_2000"]) == 2000
    assert set(se.MANUAL_CASES) == {"llm_down", "wrong_key", "postgres_down"}
