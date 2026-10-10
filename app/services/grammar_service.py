"""Grammar queries, read from the in-memory GrammarRegistry. Two query types on the same store:

  - grammar rules for concept tags (used to build the translation prompt)
  - morphology analysis of a target-language word (used by the Yopowi -> English parser)
"""

from app.models.schemas import GrammarRule
from app.registry import LanguageRegistry


def get_grammar_rules(registry: LanguageRegistry, tag_groups: list[list[str]]) -> list[GrammarRule]:
    return registry.grammar.rules_for(tag_groups)


def get_morphology_info(registry: LanguageRegistry, token: str):
    from app.controller.foreign_parser import analyze_token

    return analyze_token(token, registry)
