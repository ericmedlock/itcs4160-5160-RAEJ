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
  - app.controller.foreign_parser -> get_morphology_info
  - app.controller.translator     -> get_grammar_rules, get_rules_by_kind
  - baseline context builder      -> get_all_rules

All functions take `lang` = lang.code (e.g. "yopowi"). An unknown lang
raises ValueError; it never returns an empty list silently.
"""

from app.models.schemas import GrammarRule


def get_grammar_rules(concept_tags: list[str], lang: str) -> list[GrammarRule]:
    """Rules whose concept_tags contain ALL of `concept_tags`, ordered by rule_key.

    Uses the GIN index on concept_tags (@> operator):
        WHERE l.code = %s AND g.concept_tags @> %s::text[]

    Example: get_grammar_rules(["verb", "past", "1sg"], "yopowi")
             -> [VERB.PAST.1SG]
    Used by app.controller.translator to assemble the translation prompt.
    """
    raise NotImplementedError


def get_rules_by_kind(kind: str, lang: str) -> list[GrammarRule]:
    """All rules of one kind, ordered by rule_key.

    kind is one of: typology, orthography, affix, particle, pronoun_set,
    possessive_set, collision. Typology and orthography are needed for
    every prompt.
    """
    raise NotImplementedError


def get_all_rules(lang: str) -> list[GrammarRule]:
    """Every rule for the language, ordered by kind, then rule_key.

    Used for the full-context baseline (spec section 13). Yopowi: 68 rules.
    """
    raise NotImplementedError


def get_morphology_info(ipa_segment: str, lang: str) -> dict:
    """Affix/particle rules that can produce `ipa_segment`, plus any collision.

    Matches allomorphs via the GIN jsonb_path_ops index on doc:
        WHERE g.doc->'allomorphs' @> jsonb_build_array(
                jsonb_build_object('ipa', %s))
    and adds the COLLISION.<ipa_segment> rule if it exists, so the parser
    knows e.g. "ᵐba" may be the future particle OR the word 'should'.
    `ipa_segment` is IPA, NFC-normalized (affix conditions apply to IPA,
    not spelling).

    Example: get_morphology_info("ᵐba", "yopowi")
             -> VERB.FUTURE + the COLLISION.ᵐba doc
    Used by app.controller.foreign_parser to interpret source text with
    no trained NLP model available.
    """
    raise NotImplementedError
