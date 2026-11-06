"""
English parser (rule-based, spaCy).

Used only when the user selects English as the source language. Segments
and lemmatizes the source text so downstream lookups (app.services
.vector_service, app.services.dictionary_service) can match English
terms against target-language dictionary glosses. No LLM call is
involved on this path, since a trained NLP model (spaCy) is available
for English.
"""

from app.models.schemas import ParsedSegment
from app.nlp.lemmatizer import LemmaNormalizer


def parse(source_text: str) -> list[ParsedSegment]:
    """Lemma-segment English source text.

    Args:
        source_text: raw English input text.

    Returns:
        One segment per word (punctuation dropped): text, lemma and
        spaCy coarse POS, to query against the Vector DB and Dictionary DB.
    """
    return LemmaNormalizer().segment(source_text)
