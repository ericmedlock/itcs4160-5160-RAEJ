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

import unicodedata
from collections.abc import Collection

from app.models.schemas import ParsedSegment

# Unicode categories of characters that can be part of a word: letters and numbers. Anything else
# (punctuation, symbols, marks, modifier letters such as U+02BC) at a word's edge is punctuation,
# unless the language itself uses it (`letters`).
WORD_CATEGORIES = {"Lu", "Ll", "Lt", "Lo", "Nd", "Nl", "No"}


def is_punctuation(char: str, letters: Collection[str] = ()) -> bool:
    """True for a character that is not part of a word in this language.

    `letters`: every character the language's dictionary spellings and affixes use. A character in it
    is never punctuation, even a modifier letter or an apostrophe. The hyphen marks affix boundaries.
    """
    return char != "-" and char not in letters and unicodedata.category(char) not in WORD_CATEGORIES


def parse(source_text: str, letters: Collection[str] = ()) -> list[ParsedSegment]:
    """Split foreign-language text into whole words.

    Args:
        source_text: raw source text in the target (non-English) language.

    Returns:
        One segment per word: text = the word as written, lemma = the word
        without surrounding punctuation (see is_punctuation), lower-cased;
        part_of_speech = None. Words that are only punctuation are dropped.
    """
    segments = []
    for word in source_text.split():
        start, end = 0, len(word)
        while start < end and is_punctuation(word[start], letters):
            start += 1
        while end > start and is_punctuation(word[end - 1], letters):
            end -= 1
        normalized = word[start:end].lower()
        if normalized:
            segments.append(ParsedSegment(text=word, lemma=normalized, part_of_speech=None))
    return segments
