"""
SCRUM-157: chrF++ (sacrebleu CHRF, word_order=2) for English -> Yopowi outputs.

Both sides go through metrics.normalize first, the same as word F1 and
exact match. A failed or empty output is scored as "" (0) and stays in the
corpus. The corpus score is computed once per run; the report shows the
mean and the range across runs. Preliminary: 25 sentences, one constructed
language.
"""

from sacrebleu.metrics import CHRF

from evaluation import metrics

_CHRF = CHRF(word_order=2)


def sentence(output: str | None, gold: str) -> float:
    """chrF++ of one output against its gold reference, 0-100."""
    return _CHRF.sentence_score(metrics.normalize(output), [metrics.normalize(gold)]).score


def summary(calls: list[tuple[int, str | None, str]]) -> dict:
    """Corpus chrF++ per run from (run, output, gold) triples, plus the mean, min and max across runs."""
    by_run: dict[int, tuple[list[str], list[str]]] = {}
    for run, output, gold in calls:
        hyps, refs = by_run.setdefault(run, ([], []))
        hyps.append(metrics.normalize(output))
        refs.append(metrics.normalize(gold))
    runs = [{"run": run, "chrf": _CHRF.corpus_score(hyps, [refs]).score}
            for run, (hyps, refs) in sorted(by_run.items())]
    scores = [r["chrf"] for r in runs]
    return {"chrf_mean": metrics.mean(scores), "chrf_min": min(scores, default=None),
            "chrf_max": max(scores, default=None), "chrf_runs": runs}


def table_row(groups: list[dict], sentences: int, models: int) -> str:
    """The report's chrF++ row: mean (min-max across runs) per group, labelled preliminary."""
    label = (f"chrF++ mean (min–max across runs), preliminary: n={sentences}, one constructed language, "
             + ("one model" if models == 1 else f"{models} models"))
    return f"| {label} | " + " | ".join(_cell(g) for g in groups) + " |"


def _cell(group: dict) -> str:
    s = group["summary"]
    if s.get("chrf_mean") is None:
        return "n/a"
    if s["chrf_min"] == s["chrf_max"]:
        t = group.get("temperature")
        temperature = "server default" if t is None else f"{t:g}"
        return f"{s['chrf_mean']:.2f} (identical across {len(s['chrf_runs'])} runs, temperature {temperature})"
    return f"{s['chrf_mean']:.2f} ({s['chrf_min']:.2f}–{s['chrf_max']:.2f})"
