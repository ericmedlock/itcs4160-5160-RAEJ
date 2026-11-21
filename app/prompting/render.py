"""
Shared prompt renderers (spec: RAEJ_Ingestion_Spec.txt, section 13).

The full-context baseline and RAG print words and rules through these same
functions, so the two experiment modes differ only in which rows are
selected, never in how a word or rule looks in the prompt.
"""

import json
import re

from app.models.schemas import GrammarRule
from app.services import dictionary_service, grammar_service


# Rule kinds whose doc values are bare IPA strings (no "ipa" key).
IPA_SET_KINDS = {"pronoun_set", "possessive_set"}


def apply_orthography(ipa: str, ipa_to_spelling) -> str:
    """IPA -> spelling: the ORTHOGRAPHY rule's (ipa, spelling) pairs, applied in their stored order."""
    for source, target in ipa_to_spelling:
        ipa = ipa.replace(source, target)
    return ipa


def _with_spelling(form: dict, table) -> dict:
    """A copy of `form` with "spelling" right after its "ipa"."""
    spelled = {}
    for key, value in form.items():
        spelled[key] = value
        if key == "ipa":
            spelled["spelling"] = apply_orthography(value, table)
    return spelled


def _spell_set(value, table):
    """Every IPA string in a pronoun/possessive set as {"ipa": ..., "spelling": ...}."""
    if isinstance(value, str):
        return {"ipa": value, "spelling": apply_orthography(value, table)}
    return {key: _spell_set(item, table) for key, item in value.items()}


def spelled_doc(rule, table) -> dict:
    """The rule's doc with a spelling next to each IPA form; the rule itself is not changed."""
    if rule.kind in IPA_SET_KINDS:
        return _spell_set(rule.doc, table)
    doc = _with_spelling(rule.doc, table) if "ipa" in rule.doc else dict(rule.doc)
    if "allomorphs" in doc:
        doc["allomorphs"] = [_with_spelling(form, table) for form in doc["allomorphs"]]
    return doc


def affix_spellings(rules: list[GrammarRule]) -> tuple[list[str], list[str]]:
    """Prefix and suffix spellings from the affix and particle rules, longest first.

    Every allomorph (and a top-level ipa/position, if a doc has one) whose
    position is "prefix" or "suffix", IPA converted with the ORTHOGRAPHY
    rule's table. Allomorph conditions (#V / V#) are ignored (SCRUM-112).
    """
    table = next((r.doc.get("ipa_to_spelling", []) for r in rules if r.kind == "orthography"), [])
    found = {"prefix": set(), "suffix": set()}
    for rule in rules:
        if rule.kind not in ("affix", "particle"):
            continue
        for form in [*rule.doc.get("allomorphs", []), rule.doc]:
            if form.get("position") in found and form.get("ipa"):
                found[form["position"]].add(apply_orthography(form["ipa"], table))
    order = lambda forms: sorted(forms, key=lambda s: (-len(s), s))  # noqa: E731 - determinism only
    return order(found["prefix"]), order(found["suffix"])


# ---------------------------------------------------------------- readable text (SCRUM-129)
GRAMMAR_FORMATS = ("text", "json")

CONDITION_TEXT = {"#V": "if the stem starts with a vowel", "V#": "if the stem ends with a vowel"}
PERSON_TEXT = {"1SG": "I", "2SG": "you, one person", "3SG": "he/she/it", "3SG.M": "he", "3SG.F": "she",
               "1PL": "we", "2PL": "you all", "3PL": "they"}
# Pronoun and possessive tables, in this order (any other keys follow).
PERSONS = ("1SG", "2SG", "3SG.M", "3SG.F", "1PL", "2PL", "3PL")
SUBJECT_TEXT = {"1SG": "I", "2SG": "you", "3SG.M": "he", "3SG.F": "she", "1PL": "we", "2PL": "you all", "3PL": "they"}
OBJECT_TEXT = {"1SG": "me", "2SG": "you", "3SG.M": "him", "3SG.F": "her", "1PL": "us", "2PL": "you all", "3PL": "them"}
POSSESSIVE_TEXT = {"1SG": "my", "2SG": "your", "3SG.M": "his", "3SG.F": "her", "1PL": "our",
                   "2PL": "your (you all)", "3PL": "their"}
POS_TEXT = {"adj": "adjective"}
DERIVATION_TEXT = {"DIM": "diminutive", "AUG": "augmentative"}
WORD_ORDER_TEXT = {"S": "subject", "V": "verb", "O": "object", "IO": "indirect object"}
TYPOLOGY_TEXT = {
    "after_noun": "adjectives go after the noun",
    "before_noun": "adjectives go before the noun",
    "postposition": "postpositions: each adposition goes right after the noun phrase it governs, never before it",
    "preposition": "prepositions: each adposition goes right before the noun phrase it governs",
}
# The dictionary's part of speech for adpositions (pos table: "preposition/postposition"). When the
# TYPOLOGY rule says the language has postpositions, its entries are shown as "postposition".
ADPOSITION_POS = "prep"


def pos_names(rules) -> dict:
    """Dictionary POS codes to show differently in the prompt, from the TYPOLOGY rule among `rules`."""
    typology = next((rule.doc for rule in rules if rule.kind == "typology"), {})
    return {ADPOSITION_POS: "postposition"} if typology.get("adposition") == "postposition" else {}


def _form(ipa: str, position, table) -> str:
    """`spelling /IPA/`, with a hyphen on the side the stem attaches to."""
    spelled = apply_orthography(ipa, table)
    if position == "prefix":
        return f"{spelled}- /{ipa}-/"
    if position == "suffix":
        return f"-{spelled} /-{ipa}/"
    return f"{spelled} /{ipa}/"


def _features(doc: dict) -> str:
    features = doc.get("features", {})
    pos = POS_TEXT.get(doc.get("pos"), doc.get("pos"))
    if "person_number" in features:
        person = features["person_number"]
        return f"{pos}, {features.get('tense')} tense, {person} ({PERSON_TEXT.get(person, person)})"
    if "derivation" in features:
        name = features["derivation"]
        return f"derivation, {DERIVATION_TEXT.get(name, name.lower().replace('.', ' '))}"
    return " ".join(part for part in (pos, features.get("category")) if part)


def _allomorphs(forms: list[dict], table) -> str:
    """`prefix a- /a-/ if ...; otherwise b- /b-/` (the position word once if all forms share it)."""
    positions = {form.get("position") for form in forms}
    shared = positions.pop() if len(positions) == 1 else None
    parts = []
    for form in forms:
        text = _form(form["ipa"], form.get("position"), table)
        if shared is None:
            text = f"{form.get('position')} {text}"
        if "if" in form:
            text += " " + CONDITION_TEXT.get(form["if"], f"if {form['if']}")
        elif form.get("else"):
            text = "otherwise " + text
        parts.append(text)
    return (f"{shared} " if shared else "") + "; ".join(parts)


def _persons(doc: dict) -> list[str]:
    return [p for p in PERSONS if p in doc] + [p for p in doc if p not in PERSONS]


def _person_table(doc: dict, names: dict, table, case=None) -> str:
    cells = []
    for person in _persons(doc):
        ipa = doc[person] if case is None else doc[person].get(case)
        if ipa:
            cells.append(f"{names.get(person, person)} = {_form(ipa, None, table)}")
    return ", ".join(cells)


def _typology(doc: dict) -> str:
    parts = []
    if "word_order" in doc:
        order = doc["word_order"]
        words = [WORD_ORDER_TEXT.get(part, part) for part in order.split("-")]
        parts.append(f"word order {'–'.join(words)} ({order})")
    for field in ("adjective", "adposition"):
        if field in doc:
            parts.append(TYPOLOGY_TEXT.get(doc[field], f"{field}: {doc[field]}"))
    if doc.get("articles") == "none":
        parts.append("no articles (no 'the' or 'a')")
    elif "articles" in doc:
        parts.append(f"articles: {doc['articles']}")
    if "number_base" in doc:
        parts.append(f"number base {doc['number_base']}")
    return "; ".join(parts)


# An example clause in running text: "E.g. dog's bone.", ", e.g. "learn!"", "For example, the sentence ... ."
# From the marker to the end of its sentence (and a closing quote). The example words are in the
# source's language or about it; a small model copies them into its output.
EXAMPLE_CLAUSE = re.compile(
    r"\s*\([^()]*\b(?:e\.g\.|for example)[^()]*\)"  # (e.g. cats)
    r"|[,;]?\s*\b(?:e\.g\.|for example|example:)[^.!?]*(?:[.!?]+[\"”’']?|$)",  # E.g. ...  /  , e.g. "x!"
    re.IGNORECASE,
)


def strip_examples(text: str) -> str:
    """`text` without its example clauses (generic English markers, not per-language edits)."""
    stripped = re.sub(r"\s{2,}", " ", EXAMPLE_CLAUSE.sub("", text)).strip().rstrip(",;")
    if stripped != text and not stripped.endswith((".", "!", "?")):
        stripped += "."
    return stripped


def _typology_notes(key: str, doc: dict) -> list[str]:
    """The TYPOLOGY notes worth keeping, one line per topic.

    The notes are line fragments from the source page. Dropped: lead-ins
    ending in ":" (the examples they introduced were lost in parsing; each
    fact is in an affix or particle line) and short headings ("Perfect
    aspect"). The rest (e.g. what the perfect aspect means) is joined per
    topic, since no other line says it.
    """
    lines = []
    for section, notes in doc.get("notes", {}).items():
        topic = []
        for note in [*notes, ":"]:  # the sentinel flushes the last topic
            note = note.strip()
            heading = len(note.split()) <= 3 and not note.endswith((".", "!", "?", ",", "’", "'", '"'))
            if note.endswith(":") or heading:
                if topic:
                    lines.append(f"{key} note ({section}): {' '.join(topic)}")
                topic = []
            else:
                topic.append(note)
    return [stripped for stripped in (strip_examples(line) for line in lines) if stripped]


def _example(example) -> str:
    if isinstance(example, dict):
        return " → ".join(str(example[k]) for k in ("en", "yo") if k in example) or json.dumps(example)
    return str(example)


def render_rule_text(rule, table) -> str:
    """One readable line for a rule, starting with its rule key (spelled form first, IPA in /…/)."""
    key, kind, doc = rule.rule_key, rule.kind, rule.doc
    if kind == "affix":
        label = _features(doc)
        return f"{key}: {label + ': ' if label else ''}{_allomorphs(doc.get('allomorphs', []), table)}"
    if kind == "particle":
        forms = doc.get("allomorphs", [])
        words = " or ".join(_form(form["ipa"], None, table) for form in forms)
        place = ({form.get("position") for form in forms}.pop() if forms else None) or ""
        if place.startswith("before_"):
            place = f" before the {place[len('before_'):]}"
        elif place:
            place = f" ({place})"
        label = doc.get("features", {}).get("category")
        return f"{key}: {label + ': ' if label else ''}word {words}{place}"
    if kind == "pronoun_set":
        return (f"{key}: subject pronouns: {_person_table(doc, SUBJECT_TEXT, table, 'nom')}. "
                f"Object pronouns: {_person_table(doc, OBJECT_TEXT, table, 'acc')}.")
    if kind == "possessive_set":
        return f"{key}: possessive words: {_person_table(doc, POSSESSIVE_TEXT, table)}."
    if kind == "orthography":
        pairs = ", ".join(f"{ipa}→{spelling}" for ipa, spelling in doc.get("ipa_to_spelling", []))
        return f"{key}: forms are shown as spelling /IPA/; spelling replaces, in order: {pairs}."
    if kind == "typology":
        return "\n".join([f"{key}: {_typology(doc)}.", *_typology_notes(key, doc)])
    if kind == "collision":
        affixes, words = doc.get("affix_rules", []), doc.get("lexemes", [])
        return (f"{key}: {_form(doc['ipa'], None, table)} is both the affix{'es' if len(affixes) > 1 else ''} "
                f"{', '.join(affixes)} and the word{'s' if len(words) > 1 else ''} {', '.join(words)}.")
    if kind == "convention":
        text = next((doc[k] for k in ("rule", "text", "description") if doc.get(k)), "").rstrip(".")
        examples = "; ".join(_example(e) for e in doc.get("examples", []))
        return f"{key}: {text}." + (f" Examples: {examples}." if examples else "")
    return f"{key} [{kind}]: {json.dumps(doc, ensure_ascii=False, separators=(',', ':'))}"


def render_grammar(rules, spelling_table=None, fmt="json") -> str:
    """One line per rule, ordered by kind then rule_key.

    fmt "json": `RULE_KEY [kind] <doc as compact JSON>`, each IPA form
    (allomorphs, collision docs, pronoun and possessive sets) with its
    spelling next to it. fmt "text": render_rule_text. The spelling table
    is `spelling_table` or else the ORTHOGRAPHY rule among `rules`; with
    neither, JSON docs render as stored and text shows IPA as the spelling.
    """
    if fmt not in GRAMMAR_FORMATS:
        raise ValueError("PROMPT_GRAMMAR_FORMAT must be text or json")
    if spelling_table is None:
        spelling_table = next((rule.doc.get("ipa_to_spelling") for rule in rules
                               if rule.kind == "orthography"), None)
    ordered = sorted(rules, key=lambda rule: (rule.kind, rule.rule_key))
    if fmt == "text":
        return "\n".join(render_rule_text(rule, spelling_table or []) for rule in ordered)

    def doc(rule):
        return spelled_doc(rule, spelling_table) if spelling_table else rule.doc

    return "\n".join(
        f"{rule.rule_key} [{rule.kind}] "
        f"{json.dumps(doc(rule), ensure_ascii=False, separators=(',', ':'))}"
        for rule in ordered
    )


def render_lexicon(rows, names=None) -> str:
    """One line per lexeme, `spelling,pos_code,raw_english` (no IPA), in the order given.

    Accepts any objects with spelling, pos_code and raw_english attributes. `names` (pos_names) replaces
    some POS codes.
    """
    names = names or {}
    return "\n".join(f"{row.spelling},{names.get(row.pos_code, row.pos_code)},{row.raw_english}" for row in rows)


def render_context(rules, rows, spelling_table=None, fmt="json") -> str:
    """`## Grammar` + rendered rules + `## Dictionary` + rendered words; the prompt context in both modes."""
    return ("## Grammar\n" + render_grammar(rules, spelling_table, fmt)
            + "\n## Dictionary\n" + render_lexicon(rows, pos_names(rules)))


# Universal part-of-speech tags of function words that no lookup is made for (auxiliaries such as "can",
# the infinitive "to"): the grammar rules express them, so they are not "words with no entry".
FUNCTION_POS = {"AUX", "PART"}


def entry_labels(entries, gloss_arrow=False) -> list[str]:
    """Display lines for dictionary entries 

    `entries` are (spelling, pos, gloss) tuples. Entries with the same spelling, POS and gloss are one line.
    A spelling with several different entries shows each as "spelling (pos: gloss)"; a spelling with one
    entry is "spelling", or "spelling → gloss" when gloss_arrow is set.
    """
    distinct = list(dict.fromkeys(entries))
    count = {}
    for spelling, _, _ in distinct:
        count[spelling] = count.get(spelling, 0) + 1
    labels = []
    for spelling, pos, gloss in distinct:
        if count[spelling] > 1:
            labels.append(f"{spelling} ({pos}: {gloss})" if pos else f"{spelling} ({gloss})")
        else:
            labels.append(f"{spelling} → {gloss}" if gloss_arrow else spelling)
    return labels


def _candidates(lookup, by_id, names=None) -> str:
    names = names or {}
    return ", ".join(f"{word.spelling} [{names.get(word.pos_code, word.pos_code)}: {word.raw_english}]"
                     for word in (by_id[i] for i in lookup.lexeme_ids if i in by_id))


def render_guided_context(rules, rows, lookups, spelling_table=None, fmt="json") -> str:
    """English -> target RAG context grouped by English word (the lookups say which word each entry is for).

    `## Grammar` as in render_context, then `## Dictionary` with one line per English word:
    `so → khets [adv: so; very], lel [adv: too; so]`, then the words the grammar expresses
    (skipped by design) and the words with no entry. Rows missing from `lookups` are not listed.
    """
    by_id = {row.lexeme_id: row for row in rows}
    names = pos_names(rules)
    lines, handled, missing = [], [], []
    for lookup in lookups:
        shown = lookup.word if lookup.word.casefold() == lookup.lemma.casefold() else f"{lookup.word} ({lookup.lemma})"
        if lookup.handling.startswith("skipped") or (lookup.handling == "not looked up" and lookup.pos in FUNCTION_POS):
            handled.append(shown)
        elif lookup.handling in ("no match", "not looked up"):
            missing.append(lookup.word)
        elif lookup.lexeme_ids:
            lines.append(f"{shown} → {_candidates(lookup, by_id, names)}")
    def unique(words):  # each word once, ignoring case, in order
        first = {}
        for word in words:
            first.setdefault(word.casefold(), word)
        return ", ".join(first.values()) or "(none)"
    return ("## Grammar\n" + render_grammar(rules, spelling_table, fmt)
            + "\n## Dictionary (one line per English word; use exactly one of its candidates)\n"
            + "\n".join(lines)
            + "\n## Grammar-handled words (no dictionary entry; express them through the grammar rules)\n"
            + unique(handled)
            + "\n## No dictionary entry (the only words you may write as [UNK:word])\n"
            + unique(missing) + "\n")


def render_full_context(lang: str, fmt="json") -> str:
    """The whole grammar and dictionary of `lang` (lang.code), as the baseline prompt context."""
    return render_context(
        grammar_service.get_all_rules(lang),
        dictionary_service.get_all_lexemes(lang),
        fmt=fmt,
    )
