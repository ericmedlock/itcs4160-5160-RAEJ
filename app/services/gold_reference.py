"""
Gold reference lookup (SCRUM-137): is the source text a gold-set sentence?

Matches the text against each sentence's English (`en`) or Yopowi (`yo`)
side in data/gold_set.json, ignoring case, extra spaces and trailing
punctuation. The path is resolved from the repo root, so the same code works
on the host and in the app container (compose mounts the file read-only).
No file: no gold reference, not an error. Read on each call (no cache).
"""

import json
import re
from pathlib import Path

from app.models.schemas import GoldReference

GOLD_SET = Path(__file__).resolve().parents[2] / "data" / "gold_set.json"


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().rstrip(".!?,;:").strip().lower()


def find(text: str, path: Path | None = None) -> GoldReference | None:
    """The gold sentence whose `en` or `yo` matches `text`, or None."""
    path = path or GOLD_SET
    if not path.is_file():
        return None
    key = normalize(text)
    for sentence in json.loads(path.read_text(encoding="utf-8"))["sentences"]:
        if key in (normalize(sentence["en"]), normalize(sentence["yo"])):
            return GoldReference(**{k: sentence[k] for k in ("id", "en", "yo", "words")})
    return None


def list_sentences(path: Path | None = None) -> list[dict]:
    """Every gold sentence as {"id", "en", "yo"}, in file order (SCRUM-154). No file: []."""
    path = path or GOLD_SET
    if not path.is_file():
        return []
    return [{k: s[k] for k in ("id", "en", "yo")}
            for s in json.loads(path.read_text(encoding="utf-8"))["sentences"]]
