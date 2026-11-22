"""
SCRUM-160: build evaluation/results/results_summary.json for the web UI's Results page.

    python -m evaluation.build_results_summary

Reads only committed result files under evaluation/results/ (it never calls the LLM) and writes one
JSON with eight cards. Every number comes from a result file or is derived from one here (medians,
counts of identical runs, ratios). A card whose source file is missing or unreadable is written with
"available": false and the reason, so the page shows "Not available" instead of breaking.
Each card lists its source files with their last commit date (git), or the file date if uncommitted.
"""

from __future__ import annotations

import json
import statistics
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "evaluation" / "results"
OUT_NAME = "results_summary.json"

# The run settings of the official files. The eval files don't record them; they are the settings in
# README.md section 3 ("Tested models") under which official_*.json were produced on 2026-11-22.
OFFICIAL_CONFIG = {"model": "gpt-oss-20b", "embeddings": "nomic-embed-text", "temperature": 0, "seed": 42,
                   "server": "LM Studio", "parallel": 1}

def footer(cards: list[dict]) -> str:
    """The page's one-line caveat, with the sentence count from the official files when they are there."""
    headline = next((c for c in cards if c["id"] == "headline" and c["available"]), None)
    n = headline["data"]["config"]["sentences"] if headline else "the gold"
    return (f"Preliminary: {n} sentences, one language, one model ({OFFICIAL_CONFIG['model']}). "
            "Bigger and commercial models: Phase 2.")


CAVEAT = "Results were tuned on the same test sentences they are measured on."
MODELS_TEXT = ("All results use gpt-oss-20b on consumer hardware; the goal was to show the method works with a "
               "local open model. A 3B model (llama3.2) dropped and invented words in instructor testing. "
               "Comparing commercial APIs and larger models (e.g. Amazon Bedrock) is planned for Phase 2 "
               "(SCRUM-161).")
PARALLEL_CAPTION = ("Same prompts, seed 42, temperature 0: batching several requests at once on the model server "
                    "changes outputs.")
DIRECTIONS = (("en", "English → Yopowi", "official_en.json"), ("rev", "Yopowi → English", "official_reverse.json"))


class Missing(Exception):
    """A source file is missing or doesn't have the expected content."""


def source(results: Path, name: str) -> dict:
    """{"path", "date"} for a result file: its last commit date, else its file date, else Missing."""
    path = results / name
    if not path.is_file():
        raise Missing(f"{name} not found")
    try:
        date = subprocess.run(["git", "log", "-1", "--format=%cs", "--", str(path)], cwd=results,
                              capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        date = ""
    if not date:
        date = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).date().isoformat()
    return {"path": f"evaluation/results/{name}", "date": date}


def load(results: Path, name: str):
    try:
        return json.loads((results / name).read_text())
    except FileNotFoundError:
        raise Missing(f"{name} not found") from None
    except json.JSONDecodeError as exc:
        raise Missing(f"{name} is not valid JSON ({exc.msg})") from None


def p95(values: list[float]) -> float:
    """95th percentile, linear interpolation between the closest ranks (as evaluation.system_eval)."""
    ordered = sorted(values)
    rank = 0.95 * (len(ordered) - 1)
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def translated(summary: dict, rows: list[dict]) -> int:
    """Translated sentences: the file's own count if it has one (evaluation/official_eval.py writes it),
    else rows with a non-empty output and no fallback_code (older files have no fallback_code)."""
    if "translated" in summary:
        return summary["translated"]
    return sum(bool(row["output"].strip()) and not row.get("fallback_code") for row in rows)


def ratio(a: float, b: float) -> float:
    return round(a / b, 1)


# --- cards -------------------------------------------------------------------------------------------------

def card_headline(results: Path) -> dict:
    sources, directions = [], []
    for _, label, name in DIRECTIONS:
        sources.append(source(results, name))
        data = load(results, name)
        summary, rows = data["summary"], data["rows"]
        secs = [row["secs"] for row in rows]  # per sentence: retrieval + prompt + LLM, translator called directly
        directions.append({
            "label": label, "sentences": len(rows), "translated": translated(summary, rows),
            "chrf": summary["chrf_corpus"], "word_f1": round(summary["f1"], 3),
            "exact": summary["exact"], "order_only": summary["order_only"], "unk_total": summary["unk_total"],
            "sentences_with_unk": summary["sentences_with_unk"],
            "median_s": round(statistics.median(secs), 1), "p95_s": round(p95(secs), 1)})
    return {"sources": sources, "data": {"directions": directions,
                                         "config": {**OFFICIAL_CONFIG, "sentences": directions[0]["sentences"],
                                                    "date": sources[0]["date"]}}}


def card_prompting(results: Path) -> dict:
    sources = [source(results, "scrum127_final.json"), source(results, "scrum127_final.md")]
    data = load(results, "scrum127_final.json")
    modes, raw = {}, {}
    for group in data["groups"]:
        s = group["summary"]
        raw[group["mode"]] = (float(s["tokens_in_mean"]), s["latency_p50_ms"])
        modes[group["mode"]] = {"word_f1": round(s["word_f1"], 3), "chrf": round(s["chrf_mean"], 2),
                                "latency_p50_s": round(s["latency_p50_ms"] / 1000, 1),
                                "latency_p95_s": round(s["latency_p95_ms"] / 1000, 1),
                                "tokens_in_mean": round(float(s["tokens_in_mean"]))}
    if set(modes) != {"rag", "full"}:
        raise Missing("scrum127_final.json has no rag and full groups")
    rag, full = modes["rag"], modes["full"]
    return {"sources": sources, "data": {
        "modes": [{"label": "RAG (retrieved words)", **rag}, {"label": "Whole dictionary in the prompt", **full}],
        "ratios": {"tokens": ratio(raw["full"][0], raw["rag"][0]), "latency_median": ratio(raw["full"][1], raw["rag"][1])},
        "runs": data["runs"], "sentences": data["sentences"], "started_at": data["started_at"][:10],
        "label": "Nov 20 benchmark, earlier code; not comparable with card 1"}}


def card_rule_selection(results: Path) -> dict:
    names = ("scrum136_before.json", "scrum136_after_rerun.json", "scrum136_selected_rules.json",
             "scrum136_rule_selection.md")
    sources = [source(results, name) for name in names]
    sides, tokens = [], []
    for name, label in ((names[0], "Every rule"), (names[1], "Only the rules the sentence needs")):
        data = load(results, name)
        s = data["groups"][0]["summary"]
        tokens.append(float(s["tokens_in_mean"]))
        sides.append({"label": label, "word_f1": round(s["word_f1"], 3), "tokens_in_mean": round(float(s["tokens_in_mean"])),
                      "latency_p50_s": round(s["latency_p50_ms"] / 1000, 1),
                      "latency_p95_s": round(s["latency_p95_ms"] / 1000, 1),
                      "identical_all_runs": round(s["consistency_identical"], 2), "started_at": data["started_at"][:10]})
    return {"sources": sources, "data": {
        "sides": sides, "prompt_smaller_percent": round(100 * (1 - tokens[1] / tokens[0])),
        "label": "English → Yopowi, Nov 15, earlier code. Before: every rule except the collision notes; after: "
                 "TYPOLOGY, ORTHOGRAPHY, the derivation rules and the rules whose tags match the sentence. "
                 "The first after-run (scrum136_after.json) was disturbed by other requests; the clean rerun is shown."}}


def card_parallel(results: Path) -> dict:
    sources, p1 = [], []
    for direction, label in (("en", "English → Yopowi"), ("rev", "Yopowi → English")):
        runs = []
        for i in (1, 2, 3):
            name = f"det_p1_{direction}_{i}.json"
            sources.append(source(results, name))
            runs.append(load(results, name)["rows"])
        n = len(runs[0])
        identical = sum(len({run[k]["output"] for run in runs}) == 1 for k in range(n))
        p1.append({"label": label, "identical": identical, "sentences": n, "runs": len(runs)})
    a_name, b_name = "final_10.json", "final_11.json"
    sources += [source(results, a_name), source(results, b_name)]
    a, b = load(results, a_name)["rows"], load(results, b_name)["rows"]
    same_prompt_size = sum(x["tokens_in"] == y["tokens_in"] and x["rules"] == y["rules"] for x, y in zip(a, b))
    changed = sum(x["output"] != y["output"] for x, y in zip(a, b))
    return {"sources": sources, "data": {
        "parallel_1": p1,
        "parallel_4": {"label": "English → Yopowi", "changed": changed, "sentences": len(a), "runs": 2,
                       "same_prompt_tokens_and_rules": same_prompt_size},
        "caption": PARALLEL_CAPTION}}


def card_timing(results: Path) -> dict:
    sources = [source(results, "sprint5/system_eval.json")]
    data = load(results, "sprint5/system_eval.json")
    perf, scale = data.get("perf"), data.get("scale")
    if not perf or not scale:
        raise Missing("sprint5/system_eval.json has no perf or scale result")
    medians = {stage: perf["stages_ms"][stage]["median"] for stage in ("parse", "retrieval", "prompt", "llm")}
    total = sum(medians.values())
    stages = [{"stage": stage, "median_ms": ms, "percent": round(100 * ms / total, 1)} for stage, ms in medians.items()]
    return {"sources": sources, "data": {
        "stages": stages, "end_to_end_median_ms": perf["end_to_end_ms"]["median"],
        "sentences": perf["translated"], "recorded": {"date": perf["date"][:10], "provider": perf["provider"],
                                                      "model": perf["model"], "machine": "not recorded in the file"},
        "scale": {"factor": scale["factor"], "date": scale["date"][:10],
                  "retrieval_median_ms_1x": scale["retrieval_ms_1x"]["median"],
                  f"retrieval_median_ms_{scale['factor']}x": scale[f"retrieval_ms_{scale['factor']}x"]["median"],
                  "senses_1x": scale["rows_1x"]["senses"], f"senses_{scale['factor']}x": scale[f"rows_{scale['factor']}x"]["senses"]}}}


def parse_ui_report(text: str) -> tuple[str, list[dict]]:
    """(the report's date line, [{"test", "result"}]) from ui_test_report.md's HARD table."""
    title = text.splitlines()[0].lstrip("# ").strip() if text else ""
    tests, in_hard = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            in_hard = line.strip() == "## HARD checks"
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if in_hard and len(cells) == 2 and cells[0] not in ("Test", "---"):
            tests.append({"test": cells[0].replace("[chromium]", ""), "result": cells[1]})
    return title, tests


def card_testing(results: Path) -> dict:
    report_name, eval_name, video_name = "sprint5/ui_tests/ui_test_report.md", "sprint5/system_eval.json", \
        "sprint5/ui_tests/demo_backup.mp4"
    sources = [source(results, report_name), source(results, eval_name)]
    title, tests = parse_ui_report((results / report_name).read_text())
    if not tests:
        raise Missing(f"{report_name} has no HARD checks table")
    robustness = []
    for case, r in (load(results, eval_name).get("robustness") or {}).items():
        detail = (r.get("response") or {}).get("detail")
        message = detail if isinstance(detail, str) else (detail[0].get("msg") if isinstance(detail, list) and detail else
                                                          (r.get("response") or {}).get("translated_text") or "")
        robustness.append({"case": case, "status": r.get("status"), "outcome": r.get("outcome"), "message": message,
                           "how": r.get("note") or ""})
    video = source(results, video_name) if (results / video_name).is_file() else None
    if video:
        sources.append(video)
    return {"sources": sources, "data": {
        "ui_report": title, "ui_tests": tests, "ui_passed": sum(t["result"] == "passed" for t in tests),
        "robustness": robustness, "video": video["path"] if video else None}}


def card_explorer(results: Path) -> dict:
    sources, directions = [], []
    for key, label, name in DIRECTIONS:
        sources.append(source(results, name))
        rows = load(results, name)["rows"]
        directions.append({"key": key, "label": label, "rows": [
            {"id": r["id"], "source": r["src"], "gold": r["gold"], "output": r["output"], "word_f1": r["f1"],
             "chrf": r["chrf"], "exact": bool(r["exact"]), "rules": r["n_rules"]} for r in rows]})
    return {"sources": sources, "data": {"directions": directions}}


def card_models(results: Path) -> dict:
    return {"sources": [], "data": {"text": MODELS_TEXT}}


CARDS = (
    ("headline", "Headline results", card_headline),
    ("prompting", "Prompting technique: RAG vs. the whole dictionary (SCRUM-127)", card_prompting),
    ("rule_selection", "Rule selection: every rule vs. only the needed ones (SCRUM-136)", card_rule_selection),
    ("parallel", "Parameters: parallel 1 vs. 4 (repeatability)", card_parallel),
    ("timing", "Where the time goes (SCRUM-117)", card_timing),
    ("testing", "Testing", card_testing),
    ("explorer", "Per-sentence explorer", card_explorer),
    ("models", "Models", card_models),
)


def build(results: Path = RESULTS) -> dict:
    """Every card; a card whose files are missing or malformed has "available": false and a reason."""
    cards = []
    for card_id, title, make in CARDS:
        try:
            cards.append({"id": card_id, "title": title, "available": True, **make(results)})
        except (Missing, KeyError, TypeError, ValueError, IndexError, statistics.StatisticsError) as exc:
            reason = str(exc) if isinstance(exc, Missing) else f"unexpected content ({type(exc).__name__}: {exc})"
            cards.append({"id": card_id, "title": title, "available": False, "reason": reason, "sources": [], "data": None})
    return {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "footer": footer(cards), "caveat": CAVEAT,
            "cards": cards}


def main() -> None:
    summary = build()
    out = RESULTS / OUT_NAME
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
    for card in summary["cards"]:
        print(f"{card['id']:15} {'ok' if card['available'] else 'NOT AVAILABLE: ' + card['reason']}")
    print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
