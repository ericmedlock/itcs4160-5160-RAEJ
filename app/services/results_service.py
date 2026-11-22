"""
Results page data (SCRUM-160): evaluation/results/results_summary.json, checked against its sources.

The summary is written by `python -m evaluation.build_results_summary` from the committed result files;
this module never calls the LLM. A card whose source file is missing at request time is returned as
not available (with the reason), so the page shows "Not available" instead of stale numbers.
In Docker, evaluation/results/ is mounted read-only into the app container (docker-compose.yml).
"""

import json
from pathlib import Path

RESULTS_DIR = Path(__file__).resolve().parents[2] / "evaluation" / "results"
SUMMARY = "results_summary.json"
VIDEO = "sprint5/ui_tests/demo_backup.mp4"
VIDEO_URL = "/results/demo-video"
PREFIX = "evaluation/results/"


def video_path(results_dir: Path | None = None) -> Path | None:
    """The demo video, if it is there."""
    path = (results_dir or RESULTS_DIR) / VIDEO
    return path if path.is_file() else None


def get_results(results_dir: Path | None = None) -> dict:
    """{"available", "footer", "caveat", "generated_at", "cards"} or, without a summary, available false and a reason."""
    results_dir = results_dir or RESULTS_DIR
    try:
        summary = json.loads((results_dir / SUMMARY).read_text())
    except FileNotFoundError:
        return {"available": False, "cards": [], "footer": None,
                "reason": f"{PREFIX}{SUMMARY} not found: run python -m evaluation.build_results_summary"}
    except json.JSONDecodeError:
        return {"available": False, "cards": [], "footer": None, "reason": f"{PREFIX}{SUMMARY} is not valid JSON"}
    cards = []
    for card in summary.get("cards", []):
        missing = [s["path"] for s in card.get("sources", [])
                   if not (results_dir / s["path"].removeprefix(PREFIX)).is_file()]
        if card.get("available") and missing:
            card = {**card, "available": False, "data": None, "reason": "source file missing: " + ", ".join(missing)}
        if card.get("id") == "testing" and card.get("available"):
            card = {**card, "data": {**card["data"], "video_url": VIDEO_URL if video_path(results_dir) else None}}
        cards.append(card)
    return {"available": True, "generated_at": summary.get("generated_at"), "footer": summary.get("footer"),
            "caveat": summary.get("caveat"), "cards": cards}
