"""
E3: Round-trip consistency.

Feeds translated output back through the pipeline in reverse (target ->
English or English -> target, whichever completes the round trip) and
scores similarity against the original source text, as a proxy for
translation fidelity.
"""

from app.models.schemas import TranslationRequest


def run_round_trip_eval(test_sentences: list[TranslationRequest]) -> dict:
    """Round-trip each test sentence and score consistency against the original.

    Returns:
        A dict of round-trip consistency metrics.
    """
    raise NotImplementedError
