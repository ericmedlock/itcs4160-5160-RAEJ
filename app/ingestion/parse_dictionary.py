"""
Build-time: parse raw dictionary source material into the Postgres schema.

Reads from data/raw/, writes rows matching db/postgres_schema.sql (word,
gloss, part of speech, romanization). Must be idempotent (safe to re-run
against the same source without duplicating rows) and language-agnostic
(no component should hard-code a specific language).
"""

from pathlib import Path

from app.models.schemas import DictionaryEntry


def parse_dictionary_source(raw_path: Path, language: str) -> list[DictionaryEntry]:
    """Parse a raw dictionary source file into DictionaryEntry records.

    Args:
        raw_path: path to the raw dictionary source file under data/raw/.
        language: the target language code these entries belong to.

    Returns:
        Parsed dictionary entries ready to load into Postgres.
    """
    raise NotImplementedError
