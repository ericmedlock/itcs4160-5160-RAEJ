"""
Fallback / error handler.

Two paths, so misses and failures surface explicitly instead of failing
silently or producing a garbled translation:
  - handle_no_match: one word had no dictionary or vector match. The
    sentence is still translated; the word goes to the LLM as unknown
    (it writes [UNK:word]) and into TranslationResult.unknown_words.
  - error_result: the whole request can't be translated. Its `code`
    (TranslationResult.fallback_code) says why, so callers such as the
    API branch on it instead of parsing fallback_reason:
      llm_unavailable        LLM server unreachable or erroring
      llm_rejected           the LLM server refused the request (HTTP 400), e.g. the prompt is
                             longer than the model's loaded context window (full mode at 8,192)
      llm_bad_reply          reply was not valid JSON after a retry
      empty_translation      the translation was empty (or only spaces) after a retry
      retrieval_unavailable  database or embedding server down
      config_error           a setting is missing or invalid
      unsupported_direction  e.g. target_to_en before SCRUM-112
      no_words               the text has no letters or digits (e.g. "?!...")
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


def error_result(direction: str, reason: str, *, code: str, **fields) -> TranslationResult:
    """A TranslationResult flagged as a fallback, with no translation.

    `reason` is shown to users: it must never contain a URL, host or key.
    """
    return TranslationResult(translated_text="", direction=direction, is_fallback=True,
                             fallback_reason=reason, fallback_code=code, **fields)
