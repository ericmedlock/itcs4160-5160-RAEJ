"""Parse a Vulgar Lang .vulgar export into grammar_rule documents (INGESTION_SPEC.txt section 7).

Pure functions only: no database access.
"""

import collections
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from app.models.schemas import GrammarRuleRecord, LexemeRecord

PERSON_CODES = {
    "1st Singular": "1SG",
    "2nd Singular": "2SG",
    "3rd Singular": "3SG",
    "3rd Singular Masc": "3SG.M",
    "3rd Singular Fem": "3SG.F",
    "1st Plural": "1PL",
    "2nd Plural": "2PL",
    "3rd Plural": "3PL",
}
AFFIX_TABLE_POS = {"Noun affix table": "NOUN", "Verb affix table": "VERB", "Adjective affix table": "ADJ"}
ADJECTIVE_ORDER = {"afterAdjOrder": "after_noun", "beforeAdjOrder": "before_noun"}
ADPOSITION = {"postposition": "postposition", "preposition": "preposition"}
CONDITIONS = {"#V": "stem begins with a vowel", "V#": "stem ends with a vowel"}
STRESS_MARKS = re.compile("[ˈˌ]")
_CONDITIONAL = re.compile(r"^IF\s+(#V|V#)\s+THEN\s+(\S+)\s+ELSE\s+(\S+)$")


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


# ----------------------------------------------------------------- 7.3 allomorphs


def _affix_form(form: str) -> dict:
    form = form.strip()
    if form.endswith("-") and not form.startswith("-"):
        position = "prefix"
    elif form.startswith("-") and not form.endswith("-"):
        position = "suffix"
    else:
        raise ValueError(f"cannot tell whether {form!r} is a prefix or a suffix")
    return {"ipa": nfc(form.strip("-")), "position": position}


def parse_allomorphs(cell: str) -> list[dict]:
    cell = cell.strip()
    match = _CONDITIONAL.match(cell)
    if not match:
        return [_affix_form(cell)]
    condition, then_form, else_form = match.groups()
    return [{"if": condition, **_affix_form(then_form)}, {"else": True, **_affix_form(else_form)}]


def apply_orthography(ipa: str, ipa_to_spelling: list[list[str]]) -> str:
    """IPA -> spelling using the ordered spelling rules (stress marks dropped)."""
    text = STRESS_MARKS.sub("", ipa)
    for source, target in ipa_to_spelling:
        text = text.replace(source, target)
    return text


# ----------------------------------------------------------------- 7.1 Quill flattening


@dataclass
class QuillLine:
    text: str
    attrs: dict = field(default_factory=dict)
    is_embed: bool = False


def flatten_ops(ops: list[dict]) -> list[QuillLine]:
    """A line ends at each newline; the attributes of the op holding that newline describe the line."""
    lines, buffer = [], ""
    for op in ops:
        insert = op["insert"]
        if not isinstance(insert, str):
            lines.append(QuillLine("", {}, True))
            continue
        pieces = insert.split("\n")
        for i, piece in enumerate(pieces):
            buffer += piece
            if i < len(pieces) - 1:
                lines.append(QuillLine(buffer, dict(op.get("attributes", {}))))
                buffer = ""
    return lines


# ----------------------------------------------------------------- 7.2 tables


def _rule(rule_key, kind, tags, doc) -> GrammarRuleRecord:
    return GrammarRuleRecord(rule_key=rule_key, kind=kind, concept_tags=tags, doc=doc)


def _person(label: str, warnings: list[str]) -> str | None:
    code = PERSON_CODES.get(label.strip())
    if code is None:
        warnings.append(f"unknown person label {label!r}")
    return code


def _affix_rules(pos: str, grid: list[list[str]], section: str | None, warnings: list[str]) -> list[GrammarRuleRecord]:
    rules = []
    if grid[0][0].strip() == "" and len(grid) > 1:
        tenses = grid[0][1:]
        for row in grid[1:]:
            person = _person(row[0], warnings)
            if person is None:
                continue
            for tense, cell in zip(tenses, row[1:]):
                if cell.strip() == "-":
                    continue
                try:
                    allomorphs = parse_allomorphs(cell)
                except ValueError as exc:
                    warnings.append(f"{pos}.{tense.upper()}.{person}: {exc}")
                    continue
                rules.append(_rule(
                    f"{pos}.{tense.upper()}.{person}", "affix", [pos.lower(), tense.lower(), person.lower(), "agreement"],
                    {"pos": pos.lower(), "features": {"tense": tense.lower(), "person_number": person},
                     "allomorphs": allomorphs, "source_section": section},
                ))
        return rules

    for row in grid:
        if len(row) != 2:
            warnings.append(f"{pos} list row with {len(row)} cells skipped: {row}")
            continue
        label, value = row[0].strip(), row[1].strip()
        if value == "-":
            continue
        key = f"{pos}.{label.upper().replace(' ', '_')}"
        tags = [pos.lower(), label.lower()]
        doc = {"pos": pos.lower(), "features": {"category": label.lower()}, "source_section": section}
        if value.endswith(" -"):
            doc["allomorphs"] = [{"ipa": nfc(value[:-1].strip()), "position": f"before_{pos.lower()}"}]
            rules.append(_rule(key, "particle", tags, doc))
            continue
        try:
            doc["allomorphs"] = parse_allomorphs(value)
        except ValueError as exc:
            warnings.append(f"{key}: {exc}")
            continue
        rules.append(_rule(key, "affix", tags, doc))
    return rules


def _table_rules(caption: str | None, grid: list[list[str]], section: str | None, warnings: list[str]) -> list[GrammarRuleRecord]:
    caption = caption or ""
    if caption.startswith("Pronoun table"):
        columns = [c.strip().lower()[:3] for c in grid[0][1:]]
        doc = {}
        for row in grid[1:]:
            person = _person(row[0], warnings)
            if person:
                doc[person] = dict(zip(columns, (nfc(c.strip()) for c in row[1:])))
        return [_rule("PRON.SET", "pronoun_set", ["pronoun"], doc)]
    if caption.startswith("Determiner table"):
        doc = {}
        for row in grid[1:]:
            person = _person(row[0], warnings)
            if person:
                doc[person] = nfc(row[1].strip())
        return [_rule("POSS.DET.SET", "possessive_set", ["possessive", "determiner"], doc)]
    pos = next((code for prefix, code in AFFIX_TABLE_POS.items() if caption.startswith(prefix)), None)
    if pos is None:
        warnings.append(f"table with unknown caption {caption!r} skipped")
        return []
    return _affix_rules(pos, grid, section, warnings)


def parse_grammar_editor(ops: list[dict], lang_name: str, warnings: list[str]) -> tuple[list[GrammarRuleRecord], dict[str, list[str]]]:
    """grammarEditor ops -> (table rules, prose notes per section)."""
    rules: list[GrammarRuleRecord] = []
    notes: dict[str, list[str]] = collections.defaultdict(list)
    section = caption = None
    table: list[tuple[str, str]] = []

    def flush():
        if not table:
            return
        rows: dict[str, list[str]] = {}
        for row_id, text in table:
            rows.setdefault(row_id, []).append(text)
        rules.extend(_table_rules(caption, list(rows.values()), section, warnings))
        table.clear()

    for line in flatten_ops(ops):
        if "table" in line.attrs:
            table.append((line.attrs["table"], line.text))
            continue
        # Any non-table line ends the table, even when the next table reuses the same row ids.
        flush()
        if line.is_embed:
            continue
        if "header" in line.attrs:
            section, caption = line.text.strip(), None
        elif "code-block" in line.attrs:
            caption = line.text.strip()
        elif line.text.strip():
            notes[section or ""].append(line.text.strip().replace("{{Langname}}", lang_name))
    flush()

    seen, unique = set(), []
    for rule in rules:
        if rule.rule_key in seen:
            warnings.append(f"duplicate rule key {rule.rule_key} skipped")
            continue
        seen.add(rule.rule_key)
        unique.append(rule)
    return unique, dict(notes)


# ----------------------------------------------------------------- 7.4 - 7.6


def _value_lines(vulgar: dict, key: str) -> list[str]:
    return [line.strip() for line in vulgar.get(key, {}).get("value", "").splitlines() if line.strip()]


def _articles(notes: dict[str, list[str]]) -> str:
    lines = notes.get("Articles")
    if lines is None:
        return "unknown"
    text = " ".join(lines).lower()
    if "no definite article" in text and "indefinite article" in text:
        return "none"
    return "see_notes"


def parse_grammar_source(vulgar_path: Path, lang_code: str, lang_name: str, warnings: list[str] | None = None) -> list[GrammarRuleRecord]:
    """All grammar rules except collisions (those need the lexicon: see compute_collisions)."""
    warnings = warnings if warnings is not None else []
    vulgar = json.loads(Path(vulgar_path).read_text(encoding="utf-8"))
    rules, notes = parse_grammar_editor(vulgar["grammarEditor"]["ops"], lang_name, warnings)

    for line in _value_lines(vulgar, "derivationalAffixes"):
        name, _, cell = (part.strip() for part in line.partition("="))
        try:
            allomorphs = parse_allomorphs(cell)
        except ValueError as exc:
            warnings.append(f"DER.{name}: {exc}")
            continue
        rules.append(_rule(f"DER.{name}", "affix", ["derivation", name.lower()],
                           {"features": {"derivation": name}, "allomorphs": allomorphs}))

    spelling_rules = [[nfc(a.strip()), b.strip()] for a, _, b in (line.partition(">") for line in _value_lines(vulgar, "spellingRules"))]
    rules.append(_rule("ORTHOGRAPHY", "orthography", ["orthography", "spelling"],
                       {"ipa_to_spelling": spelling_rules, "conditions": CONDITIONS}))

    adjective_id = vulgar.get("adjectiveOrder", {}).get("radioID", "")
    adposition_id = vulgar.get("prePostPosition", {}).get("radioID", "")
    for value, known in ((adjective_id, ADJECTIVE_ORDER), (adposition_id, ADPOSITION)):
        if value not in known:
            warnings.append(f"unrecognised typology setting {value!r} kept as-is")
    rules.append(_rule("TYPOLOGY", "typology", ["typology", "word_order"], {
        "word_order": vulgar.get("sentenceWordOrder", ""),
        "adjective": ADJECTIVE_ORDER.get(adjective_id, adjective_id),
        "adposition": ADPOSITION.get(adposition_id, adposition_id),
        "articles": _articles(notes),
        "number_base": int(vulgar.get("customNumberBase", {}).get("value", "10")),
        "notes": notes,
    }))
    return rules


# ----------------------------------------------------------------- 7.7 collisions


def compute_collisions(rules: list[GrammarRuleRecord], lexemes: list[LexemeRecord]) -> list[GrammarRuleRecord]:
    """Affix/particle forms of <= 3 characters that are also whole words (matched on stored IPA as-is)."""
    forms: dict[str, set[str]] = collections.defaultdict(set)
    for rule in rules:
        if rule.kind in ("affix", "particle"):
            for allomorph in rule.doc.get("allomorphs", []):
                if len(allomorph["ipa"]) <= 3:
                    forms[allomorph["ipa"]].add(rule.rule_key)
    by_ipa: dict[str, list[LexemeRecord]] = collections.defaultdict(list)
    for lexeme in lexemes:
        by_ipa[lexeme.ipa].append(lexeme)
    collisions = []
    for ipa in sorted(forms):
        if ipa in by_ipa:
            labels = sorted({f"{x.spelling} '{x.senses[0].gloss}'" for x in by_ipa[ipa]})
            collisions.append(_rule(f"COLLISION.{ipa}", "collision", ["collision"],
                                    {"ipa": ipa, "affix_rules": sorted(forms[ipa]), "lexemes": labels}))
    return collisions
