"""
E1: Retrieval on/off comparison.

Compares translation quality with the Vector DB / Dictionary DB retrieval
path enabled vs. disabled, to measure how much the retrieval-augmented
pipeline actually helps over the bare LLM.
"""

from app.models.schemas import TranslationRequest


def run_retrieval_toggle_eval(test_sentences: list[TranslationRequest]) -> dict:
    """Score translations with retrieval on vs. off for the given test set.

    Returns:
        A dict of comparison metrics (e.g. {"with_retrieval": ..., "without_retrieval": ...}).
    """
    raise NotImplementedError
