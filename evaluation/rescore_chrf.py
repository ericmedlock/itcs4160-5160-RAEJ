"""
SCRUM-157: add chrF++ to a saved run_eval results file, without the LLM or the database.

    python -m evaluation.rescore_chrf evaluation/results/<tag>.json --tag <new tag> [--out DIR]

Adds chrF++ (SCRUM-157) and order_only (SCRUM-158, "correct words, order
differs") to each stored call, scored against its stored gold string, and writes
a NEW set of reports under <new tag> (same layout as run_eval). The input
file is only read. Before adding chrF++, word F1, exact match and the
fallback count are recomputed from the stored outputs; if any differs from
the stored summary, it stops and writes nothing.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from evaluation import chrf, metrics, run_eval

OUTPUT_SUFFIXES = [".json", ".csv", ".md", "_sentences.csv", "_word_f1.svg", "_latency.svg"]


def check(group: dict) -> dict:
    """{metric: (stored, rescored)} for every metric that does not match the stored summary."""
    calls = group["calls"]
    rescored = {
        "word_f1": metrics.mean(metrics.word_f1(c["output"], c["gold"]) for c in calls),
        "exact_match": sum(metrics.exact_match(c["output"], c["gold"]) for c in calls) / len(calls),
        "fallbacks": sum(c["output"] is None for c in calls),
    }
    return {k: (group["summary"].get(k), v) for k, v in rescored.items() if group["summary"].get(k) != v}


def rescore(path: Path, tag: str, out_dir: Path) -> dict:
    results = json.loads(Path(path).read_text(encoding="utf-8"))
    if tag == results["tag"]:
        raise SystemExit(f"--tag must differ from the input's tag ({tag!r}); the input is never overwritten.")
    existing = [p.name for p in (out_dir / f"{tag}{s}" for s in OUTPUT_SUFFIXES) if p.exists()]
    if existing:
        raise SystemExit(f"Refusing to overwrite existing files: {', '.join(existing)}")
    for g in results["groups"]:
        diffs = check(g)
        if diffs:
            raise SystemExit(f"Stored and rescored metrics differ for {g['provider']} {g['model']} "
                             f"{g['prompt_version']} (stored, rescored): {diffs}")
        for c in g["calls"]:
            c["chrf"] = chrf.sentence(c["output"], c["gold"])
            c["order_only"] = metrics.order_only_match(c["output"], c["gold"])
        g["summary"].update(chrf.summary([(c["run"], c["output"], c["gold"]) for c in g["calls"]]))
        g["summary"].update(metrics.order_only_summary([(c["id"], c["order_only"]) for c in g["calls"]]))
    results.update(tag=tag, rescored_from=Path(path).name, rescored_by="evaluation.rescore_chrf (SCRUM-157 chrF++, SCRUM-158 order_only)")
    run_eval.write_reports(results, out_dir)
    return results


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description="SCRUM-157/158: add chrF++ and order_only to a saved run_eval results file.")
    parser.add_argument("results", type=Path, help="a <tag>.json written by evaluation.run_eval")
    parser.add_argument("--tag", required=True, help="output file name stem for the new reports")
    parser.add_argument("--out", type=Path, default=None, help="output directory (default: the input's directory)")
    args = parser.parse_args(argv)
    out_dir = args.out or args.results.parent
    results = rescore(args.results, args.tag, out_dir)
    print(f"Wrote {out_dir / args.tag}.md (+ .csv, _sentences.csv, .json, .svg)")
    for g in results["groups"]:
        s = g["summary"]
        runs = ", ".join(f"run {r['run']} {r['chrf']:.2f}" for r in s["chrf_runs"])
        print(f"{g['provider']} {g['model']} {g['prompt_version']}: word F1 {run_eval.fmt(s['word_f1'], 'f3')}, "
              f"exact {run_eval.fmt(s['exact_match'], 'pct')}, fallbacks {s['fallbacks']}, chrF++ mean "
              f"{s['chrf_mean']:.2f} (min {s['chrf_min']:.2f}, max {s['chrf_max']:.2f}; {runs})")
    return results


if __name__ == "__main__":
    main()
