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

    id: str
    language: str
    concept_tags: list[str]
    description: str
    # TODO: shape this further once real grammar source material is ingested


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
