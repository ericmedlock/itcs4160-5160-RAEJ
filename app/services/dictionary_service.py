"""
Dictionary DB query interface (Postgres/SQL).

Reads the lexeme and sense tables (via the v_gloss_candidates view).
Linked to the Vector DB by sense_id (see app.services.vector_service).
A lookup miss should route through app.controller.fallback rather than
fail silently.
"""

from app.models.schemas import DictionaryEntry


def get_entry_by_id(sense_id: int) -> DictionaryEntry | None:
    """Fetch a single dictionary entry by its sense_id.

    Returns None if no entry is found; callers should route that to
    app.controller.fallback.handle_no_match.
    """
    raise NotImplementedError


def search_by_word(word: str, lang: str) -> list[DictionaryEntry]:
    """Search dictionary entries by exact/fuzzy word match in a given lang (lang.code)."""
    raise NotImplementedError
