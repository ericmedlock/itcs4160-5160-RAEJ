"""
Dictionary DB query interface (Postgres/SQL).

Reads the lexeme and sense tables (via the v_gloss_candidates view).
Linked to the Vector DB by sense_id (see app.services.vector_service).
A lookup miss should route through app.controller.fallback rather than
fail silently.
"""

from psycopg2.extras import RealDictCursor

from app import db
from app.ingestion.parse_dictionary import normalize_gloss
from app.models.schemas import Derivation, DerivationPart, DictionaryEntry, Lexeme, Sense

# Exact match on the normalized English gloss; most specific word first.
# Columns are selected in DictionaryEntry field order (search_by_word relies on it).
SEARCH_SQL = (
    "SELECT lexeme_id, sense_id, lang_code, spelling, ipa, pos_code, gloss_norm, qualifier\n"
    "FROM v_gloss_candidates\n"
    "WHERE lang_code = %s AND gloss_norm = %s\n"
    "ORDER BY sense_count, lexeme_id, sense_id"
)

# The column list is built from the Lexeme fields by name, so a new Lexeme field
# without a matching lexeme column fails loudly instead of misaligning rows.
_LEXEME_SELECT = (
    "SELECT " + ", ".join(f"x.{name}" for name in Lexeme.model_fields) + "\n"
    "FROM lexeme AS x JOIN lang AS l ON l.lang_id = x.lang_id\n"
    "WHERE l.code = %s"
)

# Every lexeme of one language (vulgar + supplement), for the full-context prompt.
ALL_LEXEMES_SQL = _LEXEME_SELECT + "\nORDER BY x.spelling, x.lexeme_id"

# Chosen lexemes (e.g. RAG candidates), ordered like ALL_LEXEMES_SQL so both
# prompt modes list the same word the same way.
LEXEMES_BY_IDS_SQL = _LEXEME_SELECT + " AND x.lexeme_id = ANY(%s)\nORDER BY x.spelling, x.lexeme_id"

SPELLINGS_SQL = ("SELECT x.spelling FROM lexeme AS x JOIN lang AS l ON l.lang_id = x.lang_id "
                 "WHERE l.code = %s")

LANG_NAME_SQL = "SELECT name FROM lang WHERE code = %s"

# Every language with its lexeme count, for the API's language list.
LANGUAGES_SQL = (
    "SELECT l.code, l.name, count(x.lexeme_id)\n"
    "FROM lang AS l LEFT JOIN lexeme AS x ON x.lang_id = l.lang_id\n"
    "GROUP BY l.lang_id\n"
    "ORDER BY l.code"
)

def get_spellings(lang: str) -> list[str]:
    """Every lexeme spelling of `lang` (lang.code). Raises app.db.DatabaseUnavailable if Postgres can't be queried."""
    return [row[0] for row in db.fetch_all(SPELLINGS_SQL, (lang,))]

def lookup_by_spelling(
    word: str,
    *,
    lang: str,
    conn,
) -> list[Lexeme]:
    """Find dictionary entries with an exact spelling."""

    with conn.cursor(cursor_factory=RealDictCursor) as cursor:
        # RealDictCursor returns rows with named fields.
        # We can pass those fields directly into our Pydantic models.

        cursor.execute(
            """
            SELECT x.*
            FROM lexeme AS x
            JOIN lang AS l ON l.lang_id = x.lang_id
            WHERE l.code = %s
              AND x.spelling = %s
            ORDER BY x.lexeme_id
            """,
            (lang, word),
        )
        # Restrict the search to the supplied language.
        # Compare the spelling exactly.
        # Return every matching entry because homographs are allowed.
        # %s placeholders keep values separate from the SQL command.

        rows = cursor.fetchall()
        # Retrieve all matching database rows.

    return [Lexeme(**row) for row in rows]
    # Convert each row into a Lexeme object.
    # **row supplies the dictionary's fields as named arguments.
    # No matches produces an empty list.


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

def get_all_lexemes(lang: str) -> list[Lexeme]:
    """Every lexeme in `lang` (lang.code), vulgar + supplement, ordered by spelling, lexeme_id.

    Raises app.db.DatabaseUnavailable if Postgres can't be queried.
    """
    fields = Lexeme.model_fields
    return [Lexeme(**dict(zip(fields, row))) for row in db.fetch_all(ALL_LEXEMES_SQL, (lang,))]

def get_lexemes_by_ids(ids: list[int], lang: str) -> list[Lexeme]:
    """The lexemes with these ids in `lang` (lang.code), ordered by spelling, lexeme_id.

    Turns vector_service.Candidate rows (which carry no raw_english) into
    lexemes for app.prompting.render. Ids not in `lang` are left out.
    Raises app.db.DatabaseUnavailable if Postgres can't be queried.
    """
    fields = Lexeme.model_fields
    rows = db.fetch_all(LEXEMES_BY_IDS_SQL, (lang, list(ids)))
    return [Lexeme(**dict(zip(fields, row))) for row in rows]

def get_lang_name(lang: str) -> str:
    """Display name (lang.name) for a lang.code, e.g. "yopowi" -> "Yopowi".

    Raises ValueError for an unknown lang, app.db.DatabaseUnavailable if
    Postgres can't be queried.
    """
    rows = db.fetch_all(LANG_NAME_SQL, (lang,))
    if not rows:
        raise ValueError(f"Unknown language: {lang!r}")
    return rows[0][0]

def get_languages() -> list[tuple[str, str, int]]:
    """(code, name, lexeme count) for every language, ordered by code.

    Raises app.db.DatabaseUnavailable if Postgres can't be queried.
    """
    return db.fetch_all(LANGUAGES_SQL)

def lookup_by_gloss(
    english: str,
    *,
    lang: str,
    conn,
) -> list[tuple[Lexeme, Sense]]:
    """Find words and senses matching a normalized English meaning."""

    # Import here to reuse the existing normalization function.
    # The ingestion parser must not import this service back.
    from app.ingestion.parse_dictionary import normalize_gloss

    gloss_norm, _ = normalize_gloss(english)
    # Apply the same cleaning used during dictionary ingestion.
    # Example: "Button (pushbutton)" becomes "button".
    # _ means we do not need the returned qualifier for this lookup.

    with conn.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            """
            SELECT
                to_jsonb(x) AS lexeme_data,
                to_jsonb(s) AS sense_data
            FROM sense AS s
            JOIN lexeme AS x ON x.lexeme_id = s.lexeme_id
            JOIN lang AS l ON l.lang_id = x.lang_id
            WHERE l.code = %s
              AND s.gloss_norm = %s
            ORDER BY x.sense_count, x.lexeme_id, s.sense_order
            """,
            (lang, gloss_norm),
        )
        # Find matching meanings and their parent words.
        # to_jsonb keeps the word fields and sense fields in separate groups.
        # psycopg2 converts these JSONB values into Python dictionaries.
        # Lower sense_count comes first: more specific words appear first.

        rows = cursor.fetchall()

    return [
        (
            Lexeme(**row["lexeme_data"]),
            Sense(**row["sense_data"]),
        )
        for row in rows
    ]
    # Each result contains two objects:
    # (the dictionary word, the meaning that matched).
    # No matches produces an empty list.


def get_derivation(
    lexeme_id: int,
    *,
    conn,
) -> list[tuple[Derivation, list[DerivationPart]]]:
    """Get a word's derivation recipes and their ordered parts."""

    results: list[tuple[Derivation, list[DerivationPart]]] = []
    # Collect each recipe together with its pieces.

    with conn.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            """
            SELECT *
            FROM derivation
            WHERE derived_lexeme_id = %s
            ORDER BY derivation_id
            """,
            (lexeme_id,),
        )
        # Find recipes belonging to this word.
        # lexeme_id is globally unique, so no language argument is needed.

        recipe_rows = cursor.fetchall()
        # Fetch recipes before using this cursor for the parts queries.

        for row in recipe_rows:
            derivation = Derivation(**row)
            # Convert the recipe row into its shared model.

            cursor.execute(
                """
                SELECT *
                FROM derivation_part
                WHERE derivation_id = %s
                ORDER BY part_order
                """,
                (derivation.derivation_id,),
            )
            # Find this recipe's pieces.
            # ORDER BY preserves the original construction sequence.

            parts = [
                DerivationPart(**part_row)
                for part_row in cursor.fetchall()
            ]
            # Convert each piece into a DerivationPart object.

            results.append((derivation, parts))
            # Keep this recipe attached to its own ordered parts.

    return results
    # A word with no stored derivation returns an empty list.
