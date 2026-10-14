"""YV: share of target-language output tokens that are real words (dictionary spelling, multi-word entry,
or stem + valid affix analysis). Catches invented words that round-trip consistency alone can miss."""

from app.controller import foreign_parser
from app.registry import LanguageRegistry


def yv_rate(text: str, registry: LanguageRegistry, grammar) -> float:
    return foreign_parser.parse(text or "", registry, grammar).validity
