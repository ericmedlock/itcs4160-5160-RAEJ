"""
Shared pydantic models / data classes used across the pipeline.

These are the common data shapes passed between the web layer, controller,
services, and ingestion layers so each component can stay decoupled from
the others' internals.
"""

from pydantic import BaseModel


class DictionaryEntry(BaseModel):
    """One sense of a dictionary word: a v_gloss_candidates row (lexeme + sense)."""

    lexeme_id: int
    sense_id: int
    lang: str  # lang.code, e.g. "yopowi"
    spelling: str
    ipa: str
    pos_code: str
    gloss_norm: str
    qualifier: str | None = None


class GrammarRule(BaseModel):
    """One row of the grammar_rule table (rule body is the JSONB doc)."""

    rule_key: str  # e.g. "VERB.PAST.1SG"
    lang: str  # lang.code, e.g. "yopowi"
    kind: str
    concept_tags: list[str]
    doc: dict


class ParsedSegment(BaseModel):
    """A single parsed unit of source text, produced by english_parser or foreign_parser."""

    text: str
    lemma: str | None = None
    part_of_speech: str | None = None


class TranslationRequest(BaseModel):
    """User-submitted translation request from the web UI."""

    source_text: str
    source_lang: str
    target_lang: str
    round_trip: bool = False


class TranslationResult(BaseModel):
    """Final translation output, or a fallback/error result."""

    translated_text: str
    direction: str
    is_fallback: bool = False
    fallback_reason: str | None = None
