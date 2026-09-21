"""
E2: Held-out dictionary word accuracy.

Scores translation accuracy on a held-out set of dictionary words/sentences
not used during ingestion, to measure generalization rather than rote
lookup performance.
"""

def run_held_out_accuracy_eval(gold_standard_path: str) -> dict:
    """Score held-out dictionary word translation accuracy.

    Args:
        gold_standard_path: path to evaluation/test_sentences/gold_standard.json.

    Returns:
        A dict of accuracy metrics.
    """
    raise NotImplementedError
