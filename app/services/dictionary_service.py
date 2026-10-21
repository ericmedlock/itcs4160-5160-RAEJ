"""
Dictionary DB query interface (Postgres/SQL).

Reads the lexeme and sense tables (via the v_gloss_candidates view).
Linked to the Vector DB by sense_id (see app.services.vector_service).
A lookup miss should route through app.controller.fallback rather than
fail silently.
"""

from app import db
from app.ingestion.parse_dictionary import normalize_gloss
from app.models.schemas import DictionaryEntry

# Exact match on the normalized English gloss; most specific word first.
# Columns are selected in DictionaryEntry field order (search_by_word relies on it).
SEARCH_SQL = (
    "SELECT lexeme_id, sense_id, lang_code, spelling, ipa, pos_code, gloss_norm, qualifier\n"
    "FROM v_gloss_candidates\n"
    "WHERE lang_code = %s AND gloss_norm = %s\n"
    "ORDER BY sense_count, lexeme_id, sense_id"
)


def get_entry_by_id(sense_id: int) -> DictionaryEntry | None:
    """Fetch a single dictionary entry by its sense_id.

    Returns None if no entry is found; callers should route that to
    app.controller.fallback.handle_no_match.
    """
    raise NotImplementedError


def search_by_word(word: str, lang: str) -> list[DictionaryEntry]:
    """Senses whose gloss_norm equals the normalized English `word`, in `lang` (lang.code).

    Exact match only (no fuzzy or vector search yet). Returns [] on a miss;
    callers should route that to app.controller.fallback.handle_no_match.
    Raises app.db.DatabaseUnavailable if Postgres can't be queried.
    """
    gloss_norm, _ = normalize_gloss(word)
    fields = DictionaryEntry.model_fields
    return [
        DictionaryEntry(**dict(zip(fields, row)))
        for row in db.fetch_all(SEARCH_SQL, (lang, gloss_norm))
    ]
