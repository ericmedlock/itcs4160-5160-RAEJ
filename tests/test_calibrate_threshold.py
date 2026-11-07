"""Tests for evaluation/calibrate_threshold.py (SCRUM-126): the threshold rule. No DB, no embedding server."""

import json
from pathlib import Path

import pytest

from evaluation.calibrate_threshold import summarize, threshold_rule

RESULTS = Path(__file__).resolve().parents[1] / "evaluation" / "results"


@pytest.mark.parametrize("max_negative, threshold", [
    (0.686, 0.69),  # Nov 5 LM Studio calibration
    (0.829, 0.83),  # Oct 15 Ollama calibration
    (0.69, 0.70),   # exactly on a step: the next step up, so the negative stays out
    (0.6999, 0.70),
])
def test_threshold_is_the_next_step_above_the_top_negative(max_negative, threshold):
    assert threshold_rule(max_negative) == threshold


def test_summarize_on_a_small_fixture():
    probes = [
        {"probe": "a", "similarity": 0.80, "rank": 1},
        {"probe": "b", "similarity": 0.72, "rank": 4},
        {"probe": "c", "similarity": 0.60, "rank": 12},
        {"probe": "d", "similarity": None, "rank": None},  # expected word not found
    ]
    negatives = [{"probe": "x", "similarity": 0.55}, {"probe": "y", "similarity": 0.713}]

    s = summarize(probes, negatives)

    assert s["threshold"] == 0.72
    assert (s["kept"], s["correct"], s["r5"], s["n"]) == (2, 3, 2, 4)  # 0.80 and 0.72 kept (>=)
    assert s["max_negative"] == 0.713 and s["negative_range"] == [0.55, 0.713]
    assert s["correct_min"] == 0.60 and s["correct_median"] == 0.72


def test_summarize_reproduces_the_nov_5_file():
    data = json.loads((RESULTS / "threshold_text-embedding-nomic-embed-text-v1.5_2026-11-05.json").read_text())

    s = summarize(data["probes"], data["negatives"])

    assert {k: data[k] for k in s} == s


def test_summarize_needs_negatives():
    with pytest.raises(ValueError, match="negative"):
        summarize([{"similarity": 0.8, "rank": 1}], [])
