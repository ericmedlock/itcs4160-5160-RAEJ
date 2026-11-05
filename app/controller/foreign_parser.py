"""
Foreign-language parser (whole-word, preliminary; SCRUM-130).

Used when the user selects the target (constructed or low-resource)
language as the source language. Splits the text into words, strips
surrounding punctuation and lower-cases each word, so the router can look
each word up by its whole spelling (app.services.dictionary_service
.lookup_by_spelling). No DB access and no LLM here.

Affix analysis (finding the stem of a prefixed or suffixed word) is not
done here; the LLM works it out from the grammar rules in the prompt.
A real affix-stripping parser comes in SCRUM-112.
"""

from app.models.schemas import ParsedSegment

PUNCTUATION = ".,?!;:\"'"


def parse(source_text: str) -> list[ParsedSegment]:
    """Split foreign-language text into whole words.

    Args:
        source_text: raw source text in the target (non-English) language.

    Returns:
        One segment per word: text = the word as written, lemma = the word
        without surrounding punctuation, lower-cased; part_of_speech = None.
        Words that are only punctuation are dropped.
    """
    segments = []
    for word in source_text.split():
        normalized = word.strip(PUNCTUATION).lower()
        if normalized:
            segments.append(ParsedSegment(text=word, lemma=normalized, part_of_speech=None))
    return segments
