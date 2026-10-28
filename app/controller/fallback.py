"""
Fallback / error handler.

Two paths, so misses and failures surface explicitly instead of failing
silently or producing a garbled translation:
  - handle_no_match: one word had no dictionary or vector match. The
    sentence is still translated; the word goes to the LLM as unknown
    (it writes [UNK:word]) and into TranslationResult.unknown_words.
  - error_result: the whole request can't be translated (LLM unreachable,
    bad JSON after a retry, unsupported direction).
"""

from dataclasses import dataclass

from app.models.schemas import TranslationResult


@dataclass(frozen=True)
class OOVWord:
    """A source word with no dictionary or vector match."""

    term: str
    source: str  # which lookup missed, e.g. "vector"


def handle_no_match(term: str, source: str) -> OOVWord:
    """Record a word that a dictionary or vector lookup missed.

    Args:
        term: the source word that could not be resolved.
        source: which lookup missed, e.g. "dictionary" or "vector".
    """
    return OOVWord(term=term, source=source)


def error_result(direction: str, reason: str, **fields) -> TranslationResult:
    """A TranslationResult flagged as a fallback, with no translation."""
    return TranslationResult(translated_text="", direction=direction,
                             is_fallback=True, fallback_reason=reason, **fields)
