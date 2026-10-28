"""
Shared prompt renderers (spec: RAEJ_Ingestion_Spec.txt, section 13).

The full-context baseline and RAG print words and rules through these same
functions, so the two experiment modes differ only in which rows are
selected, never in how a word or rule looks in the prompt.
"""

import json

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


def render_grammar(rules, spelling_table=None) -> str:
    """One line per rule, `RULE_KEY [kind] <doc as compact JSON>`, ordered by kind then rule_key.

    Each IPA form (allomorphs, collision docs, pronoun and possessive sets)
    gets its spelling next to it, from `spelling_table` or else the
    ORTHOGRAPHY rule among `rules`. With neither, docs render as stored.
    """
    if spelling_table is None:
        spelling_table = next((rule.doc.get("ipa_to_spelling") for rule in rules
                               if rule.kind == "orthography"), None)

    def doc(rule):
        return spelled_doc(rule, spelling_table) if spelling_table else rule.doc

    return "\n".join(
        f"{rule.rule_key} [{rule.kind}] "
        f"{json.dumps(doc(rule), ensure_ascii=False, separators=(',', ':'))}"
        for rule in sorted(rules, key=lambda rule: (rule.kind, rule.rule_key))
    )


def render_lexicon(rows) -> str:
    """One line per lexeme, `spelling,pos_code,raw_english` (no IPA), in the order given.

    Accepts any objects with spelling, pos_code and raw_english attributes.
    """
    return "\n".join(f"{row.spelling},{row.pos_code},{row.raw_english}" for row in rows)


def render_context(rules, rows, spelling_table=None) -> str:
    """`## Grammar` + rendered rules + `## Dictionary` + rendered words; the prompt context in both modes."""
    return "## Grammar\n" + render_grammar(rules, spelling_table) + "\n## Dictionary\n" + render_lexicon(rows)


def render_full_context(lang: str) -> str:
    """The whole grammar and dictionary of `lang` (lang.code), as the baseline prompt context."""
    return render_context(
        grammar_service.get_all_rules(lang),
        dictionary_service.get_all_lexemes(lang),
    )
