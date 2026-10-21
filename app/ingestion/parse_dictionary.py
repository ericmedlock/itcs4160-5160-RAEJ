"""
Build-time: parse raw dictionary source material into the Postgres schema.

Reads from data/conlang/, writes rows matching db/postgres_schema.sql
(lexeme, sense, derivation, derivation_part). Must be idempotent (safe to
re-run against the same source without duplicating rows) and
language-agnostic (no component should hard-code a specific language).
"""

import re
from pathlib import Path

from app.models.schemas import DictionaryEntry


def split_senses(english: str) -> list[str]:
    """Split an English cell into senses on ";" at parenthesis depth 0 only.

    "keep (save; retain); save" -> ["keep (save; retain)", "save"]
    Strips whitespace and drops empty items (spec section 5.3).
    """
    senses, depth, current = [], 0, []
    for ch in english:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == ";" and depth == 0:
            senses.append("".join(current))
            current = []
        else:
            current.append(ch)
    senses.append("".join(current))
    return [s.strip() for s in senses if s.strip()]


def normalize_gloss(gloss: str) -> tuple[str, str | None]:
    """Return (gloss_norm, qualifier) for one sense (spec section 5.4).

    "button (pushbutton)" -> ("button", "pushbutton");  "Have" -> ("have", None)
    """
    qualifiers = [q.strip() for q in re.findall(r"\(([^)]*)\)", gloss)]
    norm = re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", "", gloss)).strip().lower()
    return norm, "; ".join(qualifiers) or None


def parse_dictionary_source(raw_path: Path, lang: str) -> list[DictionaryEntry]:
    """Parse a raw dictionary source file into DictionaryEntry records.

    Args:
        raw_path: path to the raw dictionary source file under data/conlang/.
        lang: the lang.code these entries belong to.

    Returns:
        Parsed dictionary entries ready to load into Postgres.
    """
    raise NotImplementedError
