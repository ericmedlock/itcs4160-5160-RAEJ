"""
Shared prompt renderers (spec: RAEJ_Ingestion_Spec.txt, section 13).

The full-context baseline and RAG print words and rules through these same
functions, so the two experiment modes differ only in which rows are
selected, never in how a word or rule looks in the prompt.
"""

import json

from app.services import dictionary_service, grammar_service


def render_grammar(rules) -> str:
    """One line per rule, `RULE_KEY [kind] <doc as compact JSON>`, ordered by kind then rule_key."""
    return "\n".join(
        f"{rule.rule_key} [{rule.kind}] "
        f"{json.dumps(rule.doc, ensure_ascii=False, separators=(',', ':'))}"
        for rule in sorted(rules, key=lambda rule: (rule.kind, rule.rule_key))
    )


def render_lexicon(rows) -> str:
    """One line per lexeme, `spelling,pos_code,raw_english` (no IPA), in the order given.

    Accepts any objects with spelling, pos_code and raw_english attributes.
    """
    return "\n".join(f"{row.spelling},{row.pos_code},{row.raw_english}" for row in rows)


def render_context(rules, rows) -> str:
    """`## Grammar` + rendered rules + `## Dictionary` + rendered words; the prompt context in both modes."""
    return "## Grammar\n" + render_grammar(rules) + "\n## Dictionary\n" + render_lexicon(rows)


def render_full_context(lang: str) -> str:
    """The whole grammar and dictionary of `lang` (lang.code), as the baseline prompt context."""
    return render_context(
        grammar_service.get_all_rules(lang),
        dictionary_service.get_all_lexemes(lang),
    )
