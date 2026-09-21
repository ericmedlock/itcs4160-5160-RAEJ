"""
Dictionary DB query interface (Postgres/SQL).

Stores dictionary entries: word, gloss, part of speech, romanization.
Linked to the Vector DB by dictionary ID (see app.services.vector_service).
A lookup miss should route through app.controller.fallback rather than
fail silently.
"""

from app.models.schemas import DictionaryEntry


def get_entry_by_id(dictionary_id: str) -> DictionaryEntry | None:
    """Fetch a single dictionary entry by its ID.

    Returns None if no entry is found; callers should route that to
    app.controller.fallback.handle_no_match.
    """
    raise NotImplementedError


def search_by_word(word: str, language: str) -> list[DictionaryEntry]:
    """Search dictionary entries by exact/fuzzy word match in a given language."""
    raise NotImplementedError
