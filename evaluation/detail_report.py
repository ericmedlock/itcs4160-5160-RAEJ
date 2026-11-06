"""
SCRUM-114: per-sentence detail report for a run_eval results file.

    python -m evaluation.detail_report evaluation/results/<tag>.json [--gold data/gold_set.json]

Reads the results JSON written by evaluation/run_eval.py and the gold set
(for the sentence categories) and writes evaluation/results/<tag>_detail.md
next to it. No database, no LLM: every number comes from the JSON, scored
with the same helpers as run_eval (evaluation/metrics.py).
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from evaluation import metrics

REPO_ROOT = Path(__file__).resolve().parents[1]
TOP_KEYS = {"tag", "started_at", "sentences", "runs", "prompt_versions", "grammar_format", "models",
            "similarity_threshold", "fact_translation_ids", "recall", "groups"}
GROUP_KEYS = {"provider", "model", "temperature", "prompt_version", "template_hash", "summary", "calls"}
CALL_KEYS = {"id", "run", "en", "gold", "output", "word_f1", "exact", "person_missing", "total_words",
             "valid_words", "unk", "ipa", "fallback_code"}
HYPHEN_IN_WORD = re.compile(r"(?<=\w)-(?=\w)")
UNK_WORD = re.compile(r"\[UNK:([^\]]*)\]", re.IGNORECASE)
EPS = 1e-9
LEGEND = [
    ("EX", "exact match (after normalization)"),
    ("P<n>", "n person-marked verbs missing their person prefix"),
    ("U<n>", "n [UNK:...] markers"),
    ("I<n>", "n invalid output words (total − valid: not a dictionary word, even with known affixes)"),
    ("H", "hyphenated affix: a word with \"-\" between letters"),
    ("IPA", "IPA characters in the output"),
    ("FB", "fallback (no output)"),
]


def load_results(path: Path) -> dict:
    """The results dict, or SystemExit naming what is missing if the file isn't a run_eval results file."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"{path}: not a readable JSON file ({type(exc).__name__})")
    problem = _format_problem(data)
    if problem:
        raise SystemExit(f"{path}: not a run_eval results file ({problem})")
    return data


def _format_problem(data) -> str | None:
    if not isinstance(data, dict):
        return "top level is not an object"
    missing = TOP_KEYS - data.keys()
    if missing:
        return "missing keys: " + ", ".join(sorted(missing))
    if not isinstance(data["groups"], list) or not data["groups"]:
        return "no groups"
    for i, g in enumerate(data["groups"]):
        if not isinstance(g, dict) or GROUP_KEYS - g.keys():
            return f"groups[{i}] is missing keys: " + ", ".join(sorted(GROUP_KEYS - set(g or {})))
        if not g["calls"]:
            return f"groups[{i}] has no calls"
        for j, c in enumerate(g["calls"]):
            if not isinstance(c, dict) or CALL_KEYS - c.keys():
                return f"groups[{i}].calls[{j}] is missing keys: " + ", ".join(sorted(CALL_KEYS - set(c or {})))
    return None


def load_categories(path: Path) -> dict[str, list[str]]:
    sentences = json.loads(Path(path).read_text(encoding="utf-8"))["sentences"]
    return {s["id"]: list(s.get("categories", [])) for s in sentences}


# --- helpers --------------------------------------------------------------------

def _label(g: dict, many_models: bool) -> str:
    return f"{g['provider']} {g['model']} · {g['prompt_version']}" if many_models else g["prompt_version"]


def _cell(text) -> str:
    """Text safe for a markdown table cell."""
    return str(text).replace("|", "\\|").replace("\n", " ")


def _out(call: dict) -> str:
    return f"`{_cell(call['output'])}`" if call["output"] is not None else f"_fallback: {call['fallback_code']}_"


def _f(value) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def _ids(ids) -> str:
    return ", ".join(ids) if ids else "none"


def hyphenated(output: str | None) -> bool:
    return bool(HYPHEN_IN_WORD.search(output or ""))


def dehyphenated_f1(call: dict) -> float:
    """What-if word F1: hyphens between letters removed before the official normalization and scoring."""
    output = call["output"]
    return metrics.word_f1(HYPHEN_IN_WORD.sub("", output) if output is not None else None, call["gold"])


def flags(call: dict) -> str:
    out = []
    if call["output"] is None:
        out.append("FB")
    if call["exact"]:
        out.append("EX")
    if call["person_missing"]:
        out.append(f"P{call['person_missing']}")
    if call["unk"]:
        out.append(f"U{call['unk']}")
    if call["total_words"] - call["valid_words"]:
        out.append(f"I{call['total_words'] - call['valid_words']}")
    if hyphenated(call["output"]):
        out.append("H")
    if call["ipa"]:
        out.append("IPA")
    return " ".join(out) or "—"


def run_outputs(group: dict) -> dict[str, dict[int, str | None]]:
    """{sentence id: {run: output}}, in the order the sentences first appear."""
    out: dict[str, dict[int, str | None]] = {}
    for c in group["calls"]:
        out.setdefault(c["id"], {})[c["run"]] = c["output"]
    return out


def differing(group: dict) -> dict[str, dict[int, str | None]]:
    """Sentences whose normalized output is not the same in every run (the run_eval consistency rule)."""
    return {sid: runs for sid, runs in run_outputs(group).items()
            if len({metrics.normalize(o) for o in runs.values()}) > 1}


def first_run(group: dict) -> dict[str, dict]:
    run = min(c["run"] for c in group["calls"])
    return {c["id"]: c for c in group["calls"] if c["run"] == run}


# --- report ----------------------------------------------------------------------

def build(results: dict, categories: dict[str, list[str]]) -> str:
    groups = results["groups"]
    many = len({(g["provider"], g["model"]) for g in groups}) > 1
    labels = [_label(g, many) for g in groups]
    rows = [first_run(g) for g in groups]
    ids = list(rows[0])
    sentence = {sid: c for row in reversed(rows) for sid, c in row.items()}
    pair = len(groups) == 2
    lines: list[str] = []

    # 1. header
    models = "; ".join(f"{m['provider']} `{m['model']}`, temperature "
                       f"{'server default' if m['temperature'] is None else format(m['temperature'], 'g')}"
                       for m in results["models"])
    first, last = results["fact_translation_ids"]
    lines += [
        f"# Detail report · {results['tag']}",
        "",
        f"- Date: {results['started_at']}",
        f"- Model: {models}",
        f"- Grammar format: `{results['grammar_format']}` · SIMILARITY_THRESHOLD: "
        f"{results['similarity_threshold'] or 'unset'}",
        "- Prompt versions: " + ", ".join(f"`{g['prompt_version']}` (template_hash `{g['template_hash'][:12]}`)"
                                          for g in groups),
        f"- {results['sentences']} sentences × {results['runs']} run(s) · fact_translation ids {first}–{last}",
        f"- Summary metrics: [{results['tag']}.md]({results['tag']}.md)",
        "",
    ]

    # 2. consistency
    lines += ["## Consistency across runs", ""]
    diffs = {label: differing(g) for label, g in zip(labels, groups)}
    if not any(diffs.values()):
        lines += [f"Every sentence gave the same output (after normalization) in all {results['runs']} runs, "
                  "for every prompt version. The rest of this report uses run 1.", ""]
    else:
        lines += ["Some sentences gave different outputs across runs (listed below). The rest of this report "
                  "uses run 1; overall means use every run, as in the summary.", ""]
        for label, found in diffs.items():
            if not found:
                lines += [f"- **{label}**: identical in every run.", ""]
                continue
            lines += [f"**{label}**", ""]
            for sid, runs in found.items():
                lines.append(f"- {sid}")
                lines += [f"  - run {r}: `{_cell(o)}`" for r, o in sorted(runs.items())]
            lines.append("")

    # 3. per-sentence table
    head = ["id", "English", "gold Yopowi"]
    for label in labels:
        head += [f"{label} output", f"{label} F1"]
    head += (["Δ (" + f"{labels[1]} − {labels[0]})"] if pair else []) + ["flags"]
    lines += ["## Per sentence (run 1)", "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for sid in ids:
        s = sentence[sid]
        cells = [sid, _cell(s["en"]), f"`{_cell(s['gold'])}`"]
        for row in rows:
            c = row.get(sid)
            cells += [_out(c), _f(c["word_f1"])] if c else ["—", "—"]
        if pair:
            a, b = rows[0].get(sid), rows[1].get(sid)
            cells.append(f"{b['word_f1'] - a['word_f1']:+.3f}" if a and b else "—")
        cells.append("<br>".join(f"{label}: {flags(row[sid])}" for label, row in zip(labels, rows) if sid in row))
        lines.append("| " + " | ".join(cells) + " |")
    overall = [metrics.mean(c["word_f1"] for c in g["calls"]) for g in groups]
    lines += ["", "Mean word F1 over all runs: " + ", ".join(f"{label} {_f(v)}" for label, v in zip(labels, overall))
              + ".", "", "Flags: " + "; ".join(f"`{code}` {text}" for code, text in LEGEND) + ".", ""]

    # 4. version comparison
    if pair:
        a, b = rows
        common = [sid for sid in ids if sid in a and sid in b]
        delta = {sid: b[sid]["word_f1"] - a[sid]["word_f1"] for sid in common}
        won = [sid for sid in common if delta[sid] > EPS]
        tied = [sid for sid in common if abs(delta[sid]) <= EPS]
        lost = [sid for sid in common if delta[sid] < -EPS]
        lines += [f"## {labels[1]} vs {labels[0]} (run 1)", "",
                  f"- {labels[1]} better: {len(won)} ({_ids(won)})",
                  f"- Tied: {len(tied)} ({_ids(tied)})",
                  f"- {labels[1]} worse: {len(lost)} ({_ids(lost)})", ""]
        for title, chosen in [("Biggest gains", sorted(won, key=lambda s: (-delta[s], s))[:5]),
                              ("Biggest losses", sorted(lost, key=lambda s: (delta[s], s))[:5])]:
            lines += [f"**{title}**", ""]
            if not chosen:
                lines += ["- none", ""]
                continue
            lines += [f"| id | Δ | {labels[0]} | {labels[1]} | gold |", "|---|---|---|---|---|"]
            lines += [f"| {sid} | {delta[sid]:+.3f} | {_out(a[sid])} ({_f(a[sid]['word_f1'])}) | "
                      f"{_out(b[sid])} ({_f(b[sid]['word_f1'])}) | `{_cell(sentence[sid]['gold'])}` |"
                      for sid in chosen]
            lines.append("")

    # 5. by category
    cats: dict[str, list[str]] = {}
    for sid in ids:
        for cat in categories.get(sid, []):
            cats.setdefault(cat, []).append(sid)
    cat_means = {cat: [metrics.mean(row[sid]["word_f1"] for sid in members if sid in row) for row in rows]
                 for cat, members in cats.items()}
    order = sorted(cats, key=lambda cat: (cat_means[cat][0] if cat_means[cat][0] is not None else 2, cat))
    lines += ["## By category (run 1)", "",
              "Categories come from the gold set; a sentence counts in every category it has. "
              f"Sorted by {labels[0]} word F1, lowest first.", "",
              "| category | sentences | " + " | ".join(f"{label} F1" for label in labels) + " |",
              "|---|---|" + "---|" * len(labels)]
    lines += [f"| {cat} | {len(cats[cat])} | " + " | ".join(_f(v) for v in cat_means[cat]) + " |" for cat in order]
    no_cat = [sid for sid in ids if not categories.get(sid)]
    lines += ["", *([f"No category in the gold set: {_ids(no_cat)}.", ""] if no_cat else [])]

    # 6. error patterns
    lines += ["## Error patterns (run 1)", ""]
    hyph = [[sid for sid in ids if sid in row and hyphenated(row[sid]["output"])] for row in rows]
    whatif = [metrics.mean(dehyphenated_f1(c) for c in row.values()) for row in rows]
    actual = [metrics.mean(c["word_f1"] for c in row.values()) for row in rows]
    lines += ["### Hyphenated affixes", "",
              "| version | outputs with a hyphenated word | ids | word F1 (run 1) | "
              "what-if F1, hyphens removed (not the official metric) |", "|---|---|---|---|---|"]
    lines += [f"| {label} | {len(h)} of {len(row)} | {_ids(h)} | {_f(f1)} | {_f(w)} |"
              for label, row, h, f1, w in zip(labels, rows, hyph, actual, whatif)]
    lines += ["", "What-if, not the official metric: hyphens between letters are removed (`ge-lub` → `gelub`), "
              "then the output is scored with the same normalization and word F1 as run_eval.", ""]

    unk = [Counter(m.strip().lower() for c in row.values() for m in UNK_WORD.findall(c["output"] or ""))
           for row in rows]
    unk_ids = [[sid for sid in ids if sid in row and row[sid]["unk"]] for row in rows]
    lines += ["### [UNK] markers", "", "| version | markers | sentences | words (count) |", "|---|---|---|---|"]
    lines += [f"| {label} | {sum(u.values())} | {_ids(i)} | "
              + (", ".join(f"{w} ({n})" for w, n in sorted(u.items(), key=lambda x: (-x[1], x[0]))) or "none") + " |"
              for label, u, i in zip(labels, unk, unk_ids)]
    lines.append("")

    lines += ["### Invalid output words", "",
              "The results file stores only the count per output (total − valid words); which words were "
              "invalid needs the dictionary, which this report does not read.", "",
              "| version | invalid words | sentence (count): output |", "|---|---|---|"]
    for label, row in zip(labels, rows):
        bad = [(sid, row[sid]["total_words"] - row[sid]["valid_words"]) for sid in ids if sid in row]
        bad = [(sid, n) for sid, n in bad if n]
        lines.append(f"| {label} | {sum(n for _, n in bad)} | "
                     + ("<br>".join(f"{sid} ({n}): {_out(row[sid])}" for sid, n in bad) or "none") + " |")
    lines.append("")

    miss = [[(sid, row[sid]["person_missing"]) for sid in ids if sid in row and row[sid]["person_missing"]]
            for row in rows]
    lines += ["### Missing person prefixes", "", "| version | verbs | sentences (count) |", "|---|---|---|"]
    lines += [f"| {label} | {sum(n for _, n in m)} | " + (", ".join(f"{sid} ({n})" for sid, n in m) or "none") + " |"
              for label, m in zip(labels, miss)]
    lines.append("")

    # 7. retrieval probes
    recall = results["recall"]
    lines += ["## Retrieval probes (Recall@k)", ""]
    if "rows" not in recall:
        lines += [f"Skipped in this run: {recall.get('skipped', 'no probe rows')}.", ""]
        probe_rows = []
    else:
        probe_rows = recall["rows"]
        k = recall.get("k")
        lines += [f"Vector search at SIMILARITY_THRESHOLD {results['similarity_threshold'] or 'unset'}, "
                  f"top {k}.", "", "| probe | expected | rank | top candidates |", "|---|---|---|---|"]
        lines += [f"| {_cell(r['probe'])} | {_cell(r['expected'])} | "
                  f"{r['rank'] if r['rank'] is not None else 'not found'} | "
                  f"{_cell(', '.join(r['top'])) or '—'} |" for r in probe_rows]
        at1 = sum(r["rank"] == 1 for r in probe_rows)
        atk = sum(r["rank"] is not None for r in probe_rows)
        empty = sum(not r["top"] for r in probe_rows)
        lines += ["", f"- Found at rank 1: {at1} of {len(probe_rows)}",
                  f"- Found in top {k}: {atk} of {len(probe_rows)}",
                  f"- No candidate above the threshold: {empty} of {len(probe_rows)}", ""]

    # 8. notes (facts computed above)
    lines += ["## Notes", ""]
    if order:
        low = order[0]
        lines.append(f"- Lowest-scoring category for {labels[0]}: {low} ({len(cats[low])} sentences, "
                     + ", ".join(f"{label} {_f(v)}" for label, v in zip(labels, cat_means[low])) + ").")
        for i, label in enumerate(labels[1:], 1):
            scored = [c for c in cats if cat_means[c][i] is not None]
            if scored:
                low_i = min(scored, key=lambda c: (cat_means[c][i], c))
                lines.append(f"- Lowest-scoring category for {label}: {low_i} ({_f(cat_means[low_i][i])}).")
    for label, u in zip(labels, unk):
        if u:
            top = max(u.values())
            words = sorted(w for w, n in u.items() if n == top)
            if top == 1:
                lines.append(f"- {label}: no [UNK] word appears more than once ({len(words)} different words).")
            else:
                lines.append(f"- Most common [UNK] word in {label}: {', '.join(words)} ({top}"
                             + (" each)." if len(words) > 1 else ")."))
    for label, h, f1, w in zip(labels, hyph, actual, whatif):
        if h:
            lines.append(f"- {label}: {len(h)} outputs have a hyphenated word; removing the hyphens would move "
                         f"run-1 word F1 from {_f(f1)} to {_f(w)} (what-if, not the official metric).")
    if pair:
        lines.append(f"- {labels[1]} vs {labels[0]}, run 1: {len(won)} better, {len(tied)} tied, {len(lost)} worse.")
    if probe_rows:
        lines.append(f"- {empty} of {len(probe_rows)} probes returned no candidate above the threshold.")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> Path:
    parser = argparse.ArgumentParser(description="SCRUM-114: per-sentence detail report for a run_eval results file.")
    parser.add_argument("results", type=Path, help="evaluation/results/<tag>.json")
    parser.add_argument("--gold", type=Path, default=None,
                        help="gold set for the categories (default: the results file's gold_set)")
    args = parser.parse_args(argv)
    results = load_results(args.results)
    gold = args.gold or REPO_ROOT / results.get("gold_set", "data/gold_set.json")
    out = args.results.with_name(f"{args.results.stem}_detail.md")
    out.write_text(build(results, load_categories(gold)), encoding="utf-8")
    print(f"Wrote {out}")
    return out


if __name__ == "__main__":
    main()
