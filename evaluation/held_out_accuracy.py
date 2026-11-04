"""
E2: Held-out dictionary word accuracy.

Scores translation accuracy on a held-out set of dictionary words/sentences
not used during ingestion, to measure generalization rather than rote
lookup performance.
"""

from pathlib import Path


def run_held_out_accuracy_eval(gold_standard_path: str) -> dict:
    """Score held-out dictionary word translation accuracy.

    One run of prompt v1 on the gold set through evaluation.run_eval
    (which also writes its reports to evaluation/results/).

    Args:
        gold_standard_path: path to data/gold_set.json.

    Returns:
        A dict of accuracy metrics (the run_eval summary, word F1 first).
    """
    from evaluation.run_eval import DEFAULT_OUT, DEFAULT_PROBES, evaluate, parse_models

    results = evaluate(prompts=["v1"], runs=1, models=parse_models(None), gold_path=Path(gold_standard_path),
                       probes_path=DEFAULT_PROBES, out_dir=DEFAULT_OUT)
    return results["groups"][0]["summary"]
