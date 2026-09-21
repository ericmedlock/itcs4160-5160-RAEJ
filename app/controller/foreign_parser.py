"""
Foreign-language parser (LLM-based).

Used when the user selects the target (constructed or low-resource)
language as the source language. No trained NLP model exists for these
languages, so an LLM (via app.llm.client) is used to identify grammatical
concepts and word boundaries instead of a rule-based pipeline.

Queries app.services.grammar_service for morphology info to help the LLM
interpret the source text, then app.services.dictionary_service to
resolve identified terms.
"""

from app.models.schemas import ParsedSegment


def parse(source_text: str) -> list[ParsedSegment]:
    """Parse foreign-language source text using the configured LLM backend.

    Args:
        source_text: raw source text in the target (non-English) language.

    Returns:
        A list of parsed segments to query against the Dictionary DB.
    """
    raise NotImplementedError
