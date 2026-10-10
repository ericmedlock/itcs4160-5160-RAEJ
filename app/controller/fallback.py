"""Out-of-vocabulary handling: a lookup miss becomes an explicit OOV entry, never a failed request."""

from dataclasses import dataclass


@dataclass
class OOVWord:
    term: str
    lemma: str
    reason: str


def handle_no_match(term: str, lemma: str, reason: str) -> OOVWord:
    return OOVWord(term=term, lemma=lemma, reason=reason)
