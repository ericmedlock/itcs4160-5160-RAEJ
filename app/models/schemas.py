"""
Shared pydantic models / data classes used across the pipeline.

These are the common data shapes passed between the web layer, controller,
services, and ingestion layers so each component can stay decoupled from
the others' internals.
"""

from pydantic import BaseModel


class DictionaryEntry(BaseModel):
    """A single dictionary entry, as stored in the Dictionary DB (Postgres)."""

    id: str
    word: str
    gloss: str
    part_of_speech: str
    romanization: str | None = None
    language: str


class GrammarRule(BaseModel):
    """A single grammar rule or morphology record, as stored in the Grammar DB (Postgres JSONB)."""

    # id: str
    # language: str
    # concept_tags: list[str]
    # description: str
    # # TODO: shape this further once real grammar source material is ingested
    rule_id: int | None = None
    lang_id : int | None = None
    rule_key: str
    kind: str
    concept_tags: list[str]
    doc: dict[str, object]
    source_hash: str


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

class Lexeme(BaseModel):
    lexeme_id: int | None = None
    lang_id: int | None = None
    spelling: str
    ipa: str
    pos_code: str
    raw_english: str
    sense_count: int
    is_polysemous_hub: bool | None = None
    is_derived: bool = False
    source: str = "vulgar"
    source_row_hash: str

class Sense(BaseModel):
    sense_id: int | None = None
    lexeme_id: int | None = None
    sense_order: int
    gloss: str
    gloss_norm: str
    qualifier: str | None = None

class SenseRecord(BaseModel):
    sense_order: int
    gloss: str
    gloss_norm: str
    qualifier: str | None = None


class LexemeRecord(BaseModel):
    lang_code: str
    spelling: str
    ipa: str
    pos_code: str
    raw_english: str
    sense_count: int
    source: str = "vulgar"
    source_row_hash: str
    senses: list[SenseRecord]

class Derivation(BaseModel):
    derivation_id: int | None = None
    derived_lexeme_id: int | None = None
    english_head: str
    recipe: str

class DerivationPart(BaseModel):
    derivation_id: int | None = None
    part_order: int
    part_kind: str
    base_lexeme_id: int | None = None
    ref_text: str


