"""Parse the dictionary CSV and the .vulgar derivedWords list (INGESTION_SPEC.txt sections 5 and 6).

Pure functions only: no database access. Lexemes are referenced by source_row_hash.
"""

import collections
import csv
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from app.ingestion.parse_grammar import STRESS_MARKS, nfc, parse_allomorphs
from app.models.schemas import DerivationPart, DerivationRecord, LexemeRecord, SenseRecord

_AFFIX_NAME = re.compile(r"^[A-Z]+(?:\.[A-Z]+)*$")


# ----------------------------------------------------------------- 5.3 / 5.4


def split_senses(english: str) -> list[str]:
    """Split on ';' only at parenthesis depth 0."""
    parts, buffer, depth = [], "", 0
    for ch in english:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(depth - 1, 0)
        if ch == ";" and depth == 0:
            parts.append(buffer)
            buffer = ""
        else:
            buffer += ch
    parts.append(buffer)
    return [p.strip() for p in parts if p.strip()]


def normalize_gloss(gloss: str) -> tuple[str, str | None]:
    """-> (gloss_norm, qualifier). Qualifier = every top-level (...) group, joined with '; '."""
    base, qualifiers, current, depth = [], [], "", 0
    for ch in gloss:
        if ch == "(":
            if depth:
                current += ch
            depth += 1
        elif ch == ")" and depth:
            depth -= 1
            if depth:
                current += ch
            else:
                qualifiers.append(current.strip())
                current = ""
        elif depth:
            current += ch
        else:
            base.append(ch)
    gloss_norm = " ".join("".join(base).lower().split())
    qualifier = "; ".join(q for q in qualifiers if q) or None
    return gloss_norm, qualifier


def source_row_hash(lang_code: str, spelling: str, pronunciation: str, pos: str, english: str) -> str:
    return hashlib.sha1(f"{lang_code}|{spelling}|{pronunciation}|{pos}|{english}".encode()).hexdigest()


def parse_dictionary_source(csv_path: Path, lang_code: str) -> list[LexemeRecord]:
    """Columns are read by position (word, pronunciation, POS, English): the header names the language."""
    lexemes = []
    with open(csv_path, encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        next(reader)
        for line_no, row in enumerate(reader, start=2):
            if not row:
                continue
            if len(row) != 4:
                raise ValueError(f"{csv_path}:{line_no}: expected 4 columns, got {len(row)}: {row}")
            spelling, pronunciation, pos, english = row
            senses = []
            for order, gloss in enumerate(split_senses(english), start=1):
                gloss_norm, qualifier = normalize_gloss(gloss)
                senses.append(SenseRecord(sense_order=order, gloss=gloss, gloss_norm=gloss_norm, qualifier=qualifier))
            if not senses:
                raise ValueError(f"{csv_path}:{line_no}: no English senses")
            lexemes.append(LexemeRecord(
                spelling=nfc(spelling),
                ipa=nfc(pronunciation.strip().strip("/")),
                pos_code=pos.strip().removesuffix("."),
                raw_english=english,
                source_row_hash=source_row_hash(lang_code, spelling, pronunciation, pos, english),
                senses=senses,
            ))
    return lexemes


# ----------------------------------------------------------------- 6.3 recipes


@dataclass(frozen=True)
class RecipePart:
    part_kind: str
    ref_text: str
    word: str
    pos: str | None


def parse_recipe(recipe: str) -> list[RecipePart]:
    """chunk (' ' chunk)*; chunk = base ('-' AFFIX)*. A hyphen followed by a non-affix token starts another base."""
    parts = []
    for chunk in recipe.split():
        for i, token in enumerate(t for t in chunk.split("-") if t):
            if i > 0 and _AFFIX_NAME.match(token):
                parts.append(RecipePart("affix", token, token, None))
            else:
                word, _, pos = token.partition(":")
                parts.append(RecipePart("base", token, word.replace("_", " ").strip().lower(), pos.strip() or None))
    return parts


# ----------------------------------------------------------------- 6.5 conflict resolution


def recipe_fits(word_ipa: str, affixes: list[list[dict]], base_ipas: list[str]) -> bool:
    """Every affix has an allomorph at the right edge of the word; every base IPA is inside the word."""
    word = STRESS_MARKS.sub("", word_ipa)
    for allomorphs in affixes:
        if not any(
            (a["position"] == "suffix" and word.endswith(a["ipa"])) or (a["position"] == "prefix" and word.startswith(a["ipa"]))
            for a in allomorphs
        ):
            return False
    return all(STRESS_MARKS.sub("", base) in word for base in base_ipas)


def choose_recipe(head: str, recipes: list[str], fits: list[bool], warnings: list[str]) -> str:
    fitting = [recipe for recipe, fit in zip(recipes, fits) if fit]
    if len(fitting) == 1:
        return fitting[0]
    warnings.append(f"conflict unresolved for {head!r}: {recipes} ({len(fitting)} fit the word); kept the first")
    return recipes[0]


# ----------------------------------------------------------------- 6.2 / 6.4 lookups


class _LexiconIndex:
    def __init__(self, lexemes: list[LexemeRecord]):
        self.lexemes = lexemes
        self.by_gloss: dict[str, list[int]] = collections.defaultdict(list)
        self.by_norm: dict[str, list[int]] = collections.defaultdict(list)
        for i, lexeme in enumerate(lexemes):
            for sense in lexeme.senses:
                self.by_gloss[sense.gloss.lower()].append(i)
                self.by_norm[sense.gloss_norm].append(i)

    def _filter(self, indexes, pos):
        return sorted({i for i in indexes if pos is None or self.lexemes[i].pos_code == pos})

    def find(self, word: str, pos: str | None) -> list[int]:
        """Lexeme indexes (CSV order = lowest lexeme_id first) whose gloss or gloss_norm equals word."""
        exact = self._filter(self.by_gloss.get(word, []) + self.by_norm.get(word, []), pos)
        if exact:
            return exact
        return self._filter(self.by_norm.get(normalize_gloss(word)[0], []), pos)


def parse_derivations(vulgar_path: Path, lexemes: list[LexemeRecord], warnings: list[str] | None = None) -> list[DerivationRecord]:
    warnings = warnings if warnings is not None else []
    vulgar = json.loads(Path(vulgar_path).read_text(encoding="utf-8"))
    affix_forms = {}
    for line in vulgar.get("derivationalAffixes", {}).get("value", "").splitlines():
        if "=" in line:
            name, _, cell = (p.strip() for p in line.partition("="))
            try:
                affix_forms[name] = parse_allomorphs(cell)
            except ValueError:
                pass  # reported by parse_grammar_source
    index = _LexiconIndex(lexemes)

    groups: dict[tuple[int, str], list[str]] = {}
    ambiguous_heads = set()
    for line in vulgar.get("derivedWords", {}).get("value", "").splitlines():
        line = line.strip()
        if not line:
            continue
        left, sep, recipe = line.partition(" = ")
        english, sep2, pos = left.rpartition(" : ")
        if not sep or not sep2:
            warnings.append(f"malformed derivedWords line skipped: {line!r}")
            continue
        head, pos, recipe = english.split(",")[0].strip().lower(), pos.strip(), recipe.strip()
        candidates = index.find(head, pos)
        if not candidates:
            warnings.append(f"unmatched derived word {head!r} ({pos})")
            continue
        if len(candidates) > 1 and head not in ambiguous_heads:
            ambiguous_heads.add(head)
            spellings = [lexemes[i].spelling for i in candidates]
            warnings.append(f"ambiguous head {head!r} ({pos}) matches {spellings}; using {spellings[0]}")
        recipes = groups.setdefault((candidates[0], head), [])
        if recipe not in recipes:
            recipes.append(recipe)

    def resolve(part: RecipePart, derived_ipa: str) -> int | None:
        found = index.find(part.word, part.pos)
        if not found:
            warnings.append(f"unresolved base {part.ref_text!r}")
            return None
        if len(found) == 1:
            return found[0]
        # Divergence from spec 6.4 (lowest id): prefer a candidate whose IPA is inside the derived word.
        word = STRESS_MARKS.sub("", derived_ipa)
        in_word = [i for i in found if STRESS_MARKS.sub("", lexemes[i].ipa) in word]
        chosen, how = (in_word[0], "form match") if in_word else (found[0], "lowest")
        warnings.append(f"ambiguous base {part.ref_text!r} matches {[lexemes[i].spelling for i in found]}; using {lexemes[chosen].spelling} ({how})")
        return chosen

    derivations = []
    for (derived, head), recipes in groups.items():
        keep = recipes[0]
        if len(recipes) > 1:
            fits = []
            for recipe in recipes:
                parts = parse_recipe(recipe)
                affixes = [affix_forms.get(p.word, []) for p in parts if p.part_kind == "affix"]
                bases = [index.find(p.word, p.pos) for p in parts if p.part_kind == "base"]
                fits.append(recipe_fits(lexemes[derived].ipa, affixes, [lexemes[b[0]].ipa for b in bases if b]))
            keep = choose_recipe(head, recipes, fits, warnings)
        parts = []
        for order, part in enumerate(parse_recipe(keep), start=1):
            base = resolve(part, lexemes[derived].ipa) if part.part_kind == "base" else None
            parts.append(DerivationPart(
                part_order=order, part_kind=part.part_kind, ref_text=part.ref_text,
                base_row_hash=lexemes[base].source_row_hash if base is not None else None,
            ))
        derivations.append(DerivationRecord(derived_row_hash=lexemes[derived].source_row_hash, english_head=head, recipe=keep, parts=parts))
    return derivations
