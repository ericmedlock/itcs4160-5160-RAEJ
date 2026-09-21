"""
Fallback / error handler.

Handles the "no match found" path from app.services.dictionary_service
and app.services.vector_service, so lookup misses surface to the user
(or to the evaluation harness) explicitly rather than failing silently
or producing a garbled translation.
"""

from app.models.schemas import TranslationResult


def handle_no_match(term: str, source: str) -> TranslationResult:
    """Produce a fallback result when a dictionary or vector lookup misses.

    Args:
        term: the term that could not be resolved.
        source: which lookup missed, e.g. "dictionary" or "vector".

    Returns:
        A TranslationResult flagged as a fallback/error state.
    """
    raise NotImplementedError
