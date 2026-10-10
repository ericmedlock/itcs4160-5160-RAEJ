"""Round-trip scoring and small statistics helpers (build plan 8.6)."""

import re
import statistics

from app.scoring import ARTICLES, lemma_f1, normalize_for_rt, rt_score  # noqa: F401  (re-exported for the harness)


def percentile(values: list[float], pct: float) -> float:
    """Linear interpolation between closest ranks (numpy's default)."""
    ordered = sorted(values)
    if not ordered:
        return 0.0
    position = (len(ordered) - 1) * pct / 100
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def summarize_rt(scores: list[float], threshold: float = 0.8) -> dict:
    if not scores:
        return {"mean": 0.0, "median": 0.0, "pass_rate": 0.0, "n": 0, "threshold": threshold}
    return {
        "mean": round(statistics.fmean(scores), 4),
        "median": round(statistics.median(scores), 4),
        "pass_rate": round(sum(1 for s in scores if s >= threshold) / len(scores), 4),
        "n": len(scores),
        "threshold": threshold,
    }


def english_leak(target_text: str) -> bool:
    """True if the target-language output kept English words in [brackets] (inflates round-trip scores)."""
    return bool(re.search(r"\[[^\]]+\]", target_text or ""))
