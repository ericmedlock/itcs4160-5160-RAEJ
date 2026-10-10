"""RT (primary metric): English -> target -> English, scored with fuzzy matching after normalization."""

from app.controller.router import TranslationEngine
from evaluation.metrics import english_leak, lemma_f1, rt_score


def run_round_trip(engine: TranslationEngine, sentence: dict, retrieval: bool) -> dict:
    """One sentence; errors are recorded (score 0), not raised, so one bad reply does not stop the run."""
    row = {"id": sentence["id"], "english": sentence["english"], "retrieval": retrieval}
    try:
        outcome = engine.translate(sentence["english"], "en", engine.registry.code, round_trip=True, retrieval=retrieval)
    except Exception as exc:  # noqa: BLE001 - evaluation keeps going and reports the failure
        return {**row, "error": f"{type(exc).__name__}: {exc}", "rt": 0.0, "f1": 0.0, "yv": 0.0}
    back = outcome.back_translation or ""
    return {
        **row,
        "forward": outcome.translation,
        "back": back,
        "rt": rt_score(sentence["english"], back),
        "f1": round(lemma_f1(sentence["english"], back), 4),
        "yv": round(outcome.analyses.validity, 4) if outcome.analyses else 0.0,
        "english_leak": english_leak(outcome.translation),
        "unknown_tokens": outcome.analyses.unknown if outcome.analyses else [],
        "oov": [o.term for o in outcome.oov],
        "rules": outcome.rules_used,
        "timings": outcome.timings,
        "attempts": outcome.attempts,
        "tokens_in": outcome.tokens_in,
        "tokens_out": outcome.tokens_out,
        "outcome": outcome,
    }
