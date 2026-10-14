"""
Grammar DB query interface (Postgres grammar_rule table, JSONB docs).

Every function queries Postgres when it is called, scoped to ONE language.
There is deliberately NO in-memory registry or startup cache:
  - the LLM call dominates request latency, so caching saves nothing noticeable;
  - queries always see the latest ingest (no reload/restart after re-ingesting);
  - with many languages, nothing is loaded that isn't asked for, and one bad
    language can't block app startup.
If profiling ever shows a need, add caching INSIDE these functions; callers
don't change. Spec: RAEJ_Ingestion_Spec.txt, section 7.10.

Callers:
  - app.grammar.SqlGrammarSource.rules_for -> get_grammar_rules (translation prompt, per tag group)
  - app.grammar.SqlGrammarSource.grammar   -> get_all_rules (target-language parser: needs every affix
    form in both IPA and spelling, because it reads spelled words)
  - get_rules_by_kind / get_morphology_info: available for other callers and the team's rebuild

All functions take `lang` = lang.code (e.g. "yopowi") and an optional open
psycopg2 connection (`conn`); without one they open and close their own.
An unknown lang raises ValueError; it never returns an empty list silently.
"""

import unicodedata

import psycopg2.extras

from app.models.schemas import GrammarRule

RULE_COLUMNS = "g.rule_key, g.kind, g.concept_tags, g.doc"


def _run(conn, lang: str, where: str, params: tuple, order: str = "g.rule_key") -> list[GrammarRule]:
    own = conn is None
    if own:
        from db.connection import connect

        conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT lang_id FROM lang WHERE code = %s", (lang,))
            row = cur.fetchone()
            if row is None:
                raise ValueError(f"unknown language {lang!r}: not in the lang table (run the ingest pipeline)")
            cur.execute(f"SELECT {RULE_COLUMNS} FROM grammar_rule g WHERE g.lang_id = %s AND {where} ORDER BY {order}",
                        (row[0], *params))
            return [GrammarRule(rule_key=k, lang=lang, kind=kind, concept_tags=tags, doc=doc) for k, kind, tags, doc in cur.fetchall()]
    finally:
        if own:
            conn.close()


def get_grammar_rules(concept_tags: list[str], lang: str, conn=None) -> list[GrammarRule]:
    """Rules whose concept_tags contain ALL of `concept_tags`, ordered by rule_key.

    Uses the GIN index on concept_tags (@> operator):
        WHERE l.code = %s AND g.concept_tags @> %s::text[]

    Example: get_grammar_rules(["verb", "past", "1sg"], "yopowi")
             -> [VERB.PAST.1SG]
    Used (once per concept-tag group) to assemble the translation prompt.
    """
    return _run(conn, lang, "g.concept_tags @> %s::text[]", (list(concept_tags),))


def get_rules_by_kind(kind: str, lang: str, conn=None) -> list[GrammarRule]:
    """All rules of one kind, ordered by rule_key.

    kind is one of: typology, orthography, affix, particle, pronoun_set,
    possessive_set, collision. Typology and orthography are needed for
    every prompt.
    """
    return _run(conn, lang, "g.kind = %s", (kind,))


def get_all_rules(lang: str, conn=None) -> list[GrammarRule]:
    """Every rule for the language, ordered by kind, then rule_key.

    Used for the full-context baseline (spec section 13) and by the
    target-language parser. Yopowi: 68 rules.
    """
    return _run(conn, lang, "true", (), order="g.kind, g.rule_key")


def get_morphology_info(ipa_segment: str, lang: str, conn=None) -> dict:
    """Affix/particle rules that can produce `ipa_segment`, plus any collision.

    Matches allomorphs via the GIN jsonb_path_ops index on doc:
        WHERE g.doc->'allomorphs' @> jsonb_build_array(
                jsonb_build_object('ipa', %s))
    and adds the COLLISION.<ipa_segment> rule if it exists, so the parser
    knows e.g. "ᵐba" may be the future particle OR the word 'should'.
    `ipa_segment` is IPA, NFC-normalized (affix conditions apply to IPA,
    not spelling).

    Example: get_morphology_info("ᵐba", "yopowi")
             -> {"rules": [VERB.FUTURE], "collision": COLLISION.ᵐba}
    """
    segment = unicodedata.normalize("NFC", ipa_segment)
    rules = _run(conn, lang, "g.doc->'allomorphs' @> %s",
                 (psycopg2.extras.Json([{"ipa": segment}]),))
    collision = _run(conn, lang, "g.rule_key = %s", (f"COLLISION.{segment}",))
    return {"rules": rules, "collision": collision[0] if collision else None}
