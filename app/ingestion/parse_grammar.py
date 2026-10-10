"""
Build-time: parse raw grammar documentation into grammar_rule documents
(Postgres JSONB).

Reads from data/raw/, writes documents queryable by
app.services.grammar_service (morphology info and grammar rules). Must be
idempotent and language-agnostic.
"""

from pathlib import Path

from app.models.schemas import GrammarRule


def parse_grammar_source(raw_path: Path, language: str) -> list[GrammarRule]:
    """Parse a raw grammar source file into GrammarRule records.

    Args:
        raw_path: path to the raw grammar documentation under data/raw/.
        language: the target language code these rules belong to.

    Returns:
        Parsed grammar rules ready to load into the Postgres grammar_rule table.
    """
    raise NotImplementedError
