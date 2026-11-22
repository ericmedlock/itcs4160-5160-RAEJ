"""SCRUM-160: the Results page data (evaluation/build_results_summary.py, app/services/results_service.py, routes)."""

import json
import shutil

from fastapi.testclient import TestClient

from app import main
from app.services import results_service
from evaluation import build_results_summary as brs

client = TestClient(main.app)
CARD_IDS = ["headline", "prompting", "rule_selection", "parallel", "timing", "testing", "explorer", "models"]


def _cards(summary: dict) -> dict:
    return {card["id"]: card for card in summary["cards"]}


def _official(name: str) -> dict:
    return json.loads((brs.RESULTS / name).read_text())


def test_every_card_builds_from_the_committed_files_in_order() -> None:
    summary = brs.build()

    assert [card["id"] for card in summary["cards"]] == CARD_IDS
    assert all(card["available"] for card in summary["cards"]), [(c["id"], c.get("reason")) for c in summary["cards"]]
    assert all(card["sources"] for card in summary["cards"] if card["id"] != "models")
    assert summary["footer"].startswith("Preliminary: 25 sentences")


def test_headline_numbers_are_the_official_files() -> None:
    headline = _cards(brs.build())["headline"]["data"]

    for direction, name in zip(headline["directions"], ("official_en.json", "official_reverse.json")):
        official = _official(name)
        assert direction["chrf"] == official["summary"]["chrf_corpus"]
        assert direction["exact"] == official["summary"]["exact"]
        assert direction["word_f1"] == round(official["summary"]["f1"], 3)
        assert direction["translated"] == sum(bool(row["output"].strip()) for row in official["rows"])
        assert direction["sentences"] == len(official["rows"])


def test_committed_summary_matches_a_fresh_build() -> None:
    """results_summary.json is regenerated whenever a result file it reads changes (dates aside)."""
    def strip(summary):
        return [{**card, "sources": [s["path"] for s in card["sources"]]} for card in summary["cards"]]

    committed = json.loads((brs.RESULTS / brs.OUT_NAME).read_text())
    assert strip(committed) == strip(brs.build())


def test_a_missing_file_makes_only_its_cards_not_available(tmp_path) -> None:
    for name in ("official_en.json", "official_reverse.json"):
        shutil.copy(brs.RESULTS / name, tmp_path / name)

    cards = _cards(brs.build(tmp_path))

    assert cards["headline"]["available"] and cards["explorer"]["available"] and cards["models"]["available"]
    assert not cards["prompting"]["available"]
    assert cards["prompting"]["reason"] == "scrum127_final.json not found"
    assert cards["prompting"]["data"] is None


def _rows(outputs, tokens=100):
    return {"summary": {}, "rows": [{"output": o, "tokens_in": tokens, "rules": ["A"]} for o in outputs]}


def test_parallel_card_counts_identical_and_changed_outputs(tmp_path) -> None:
    for direction in ("en", "rev"):
        for i in (1, 2, 3):
            outputs = ["a", "b", "c"] if direction == "en" or i < 3 else ["a", "b", "x"]
            (tmp_path / f"det_p1_{direction}_{i}.json").write_text(json.dumps(_rows(outputs)))
    (tmp_path / "final_10.json").write_text(json.dumps(_rows(["a", "b", "c"])))
    (tmp_path / "final_11.json").write_text(json.dumps(_rows(["a", "y", "z"])))

    data = brs.card_parallel(tmp_path)["data"]

    assert [(x["identical"], x["sentences"]) for x in data["parallel_1"]] == [(3, 3), (2, 3)]
    assert data["parallel_4"]["changed"] == 2 and data["parallel_4"]["same_prompt_tokens_and_rules"] == 3


def test_ui_report_parser_reads_the_hard_table() -> None:
    text = ("# UI test report (2026-11-22 10:10)\n\n## HARD checks\n\n| Test | Result |\n|---|---|\n"
            "| test_01_page_load[chromium] | passed |\n| test_02_x[chromium] | failed |\n\n## SOFT checks\n\n"
            "| Test | Check |\n|---|---|\n| a | b |\n")

    title, tests = brs.parse_ui_report(text)

    assert title == "UI test report (2026-11-22 10:10)"
    assert tests == [{"test": "test_01_page_load", "result": "passed"}, {"test": "test_02_x", "result": "failed"}]


# --- API and pages ----------------------------------------------------------------------------------------

def test_api_results_returns_every_card() -> None:
    response = client.get("/api/results")

    assert response.status_code == 200
    body = response.json()
    assert body["available"] and [card["id"] for card in body["cards"]] == CARD_IDS


def test_api_marks_a_card_not_available_when_its_source_file_is_gone(tmp_path, monkeypatch) -> None:
    summary = {"footer": "f", "cards": [
        {"id": "headline", "title": "H", "available": True, "data": {"x": 1},
         "sources": [{"path": "evaluation/results/official_en.json", "date": "2026-11-22"}]},
        {"id": "models", "title": "M", "available": True, "data": {"text": "t"}, "sources": []}]}
    (tmp_path / "results_summary.json").write_text(json.dumps(summary))
    monkeypatch.setattr(results_service, "RESULTS_DIR", tmp_path)

    cards = _cards(client.get("/api/results").json())

    assert not cards["headline"]["available"] and cards["headline"]["data"] is None
    assert cards["headline"]["reason"] == "source file missing: evaluation/results/official_en.json"
    assert cards["models"]["available"]


def test_api_without_a_summary_is_not_available(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(results_service, "RESULTS_DIR", tmp_path)

    body = client.get("/api/results").json()

    assert body["available"] is False and body["cards"] == []
    assert "build_results_summary" in body["reason"]


def test_results_page_and_the_nav_on_both_pages() -> None:
    results, translate = client.get("/results"), client.get("/")

    assert results.status_code == 200 and '<a href="/">Translate</a>' in results.text
    assert '<a href="/results">Results</a>' in translate.text
    assert {"/results", "/api/results"} <= set(client.get("/openapi.json").json()["paths"])


def test_demo_video_is_served_or_404(tmp_path, monkeypatch) -> None:
    assert client.get("/results/demo-video").status_code == (200 if results_service.video_path() else 404)
    monkeypatch.setattr(results_service, "RESULTS_DIR", tmp_path)
    assert client.get("/results/demo-video").status_code == 404


# --- SCRUM-160 A2: fallback codes in eval output ----------------------------------------------------------

def test_translated_prefers_the_files_own_count_then_skips_fallback_rows() -> None:
    rows = [{"output": "a"}, {"output": ""}, {"output": "b", "fallback_code": "llm_bad_reply"}]

    assert brs.translated({"translated": 7}, rows) == 7
    assert brs.translated({}, rows) == 1


def test_official_eval_summary_counts_translated_and_fallback_codes() -> None:
    from evaluation import official_eval

    def row(output, code=None):
        return {"output": output, "gold": "x y", "f1": 0.5, "exact": False, "order_only": False, "unk": 0,
                "fallback_code": code}

    summary = official_eval.summarize([row("x y"), row("", "llm_bad_reply"), row("", "empty_translation")], "rev")

    assert summary["translated"] == 1
    assert summary["fallback_codes"] == {"llm_bad_reply": 1, "empty_translation": 1}
