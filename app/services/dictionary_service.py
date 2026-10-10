"""Dictionary lookups, read from the in-memory LanguageRegistry (loaded from Postgres at startup)."""

from app.registry import LanguageRegistry, Lexeme, Sense


def lookup_gloss(registry: LanguageRegistry, gloss_norm: str) -> list[tuple[Lexeme, Sense]]:
    """English gloss -> candidate words, most specific (fewest senses) first."""
    return registry.lexicon.by_gloss.get(gloss_norm.lower(), [])


def lookup_spelling(registry: LanguageRegistry, spelling: str) -> list[Lexeme]:
    return registry.lexicon.by_spelling.get(spelling.lower(), [])
