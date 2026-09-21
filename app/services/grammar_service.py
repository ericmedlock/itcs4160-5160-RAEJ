"""
Grammar DB query interface (MongoDB).

Supports two distinct query types against the same store:
  - morphology info, used by app.controller.foreign_parser
  - grammar rules, used by app.controller.translator

Settled on pymongo/MongoDB for this store; no need to hedge on the
backend choice.
"""

from app.models.schemas import GrammarRule


def get_morphology_info(word_or_segment: str, language: str) -> dict:
    """Fetch morphology info for a word/segment in the given language.

    Used by app.controller.foreign_parser to interpret source text with
    no trained NLP model available.
    """
    raise NotImplementedError


def get_grammar_rules(concept_tags: list[str], language: str) -> list[GrammarRule]:
    """Fetch grammar rules matching the given concept tags in the given language.

    Used by app.controller.translator to assemble the translation prompt.
    """
    raise NotImplementedError
