"""
Direction router.

A plain conditional (no LLM involved) that dispatches a translation
request to the correct parser based on the user's explicitly selected
source language:
  - English source -> app.controller.english_parser (rule-based, spaCy)
  - Foreign-language source -> app.controller.foreign_parser (LLM-based)

The chosen parser's output feeds into app.controller.translator to
produce the final translation.
"""

from app.models.schemas import TranslationRequest, TranslationResult


def route(request: TranslationRequest) -> TranslationResult:
    """Dispatch a translation request to the appropriate parser and translator.

    Args:
        request: user-submitted source text, source language, and target language.

    Returns:
        The final TranslationResult produced by the main translator.
    """
    raise NotImplementedError
