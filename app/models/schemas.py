"""Shared pydantic models passed between the ingestion, services, controller and web layers."""

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, computed_field

# ----------------------------------------------------------------- ingestion records


class SenseRecord(BaseModel):
    sense_order: int
    gloss: str
    gloss_norm: str
    qualifier: str | None = None


class LexemeRecord(BaseModel):
    spelling: str
    ipa: str
    pos_code: str
    raw_english: str
    source_row_hash: str
    senses: list[SenseRecord]

    @property
    def sense_count(self) -> int:
        return len(self.senses)


class DerivationPart(BaseModel):
    part_order: int
    part_kind: Literal["base", "affix"]
    ref_text: str
    base_row_hash: str | None = None


class DerivationRecord(BaseModel):
    derived_row_hash: str
    english_head: str
    recipe: str
    parts: list[DerivationPart]


class GrammarRuleRecord(BaseModel):
    rule_key: str
    kind: Literal["typology", "orthography", "affix", "particle", "pronoun_set", "possessive_set", "collision"]
    concept_tags: list[str]
    doc: dict

    @computed_field
    @property
    def source_hash(self) -> str:
        return hashlib.sha1(json.dumps(self.doc, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class IngestReport(BaseModel):
    lang_code: str
    counts: dict[str, int]
    stale_removed: dict[str, int]
    warnings: list[str]

    def render(self) -> str:
        lines = [f"IngestReport lang={self.lang_code}"]
        lines += [f"  {name:<30} {value:>6}" for name, value in self.counts.items()]
        lines.append(f"  stale removed: {self.stale_removed}")
        lines.append(f"  warnings ({len(self.warnings)}):")
        lines += [f"    - {w}" for w in self.warnings]
        return "\n".join(lines)


# ----------------------------------------------------------------- runtime shapes


class DictionaryEntry(BaseModel):
    """One lexeme with the sense that matched a lookup."""

    lexeme_id: int
    lang: str
    spelling: str
    ipa: str
    pos_code: str
    sense_count: int
    gloss: str | None = None
    qualifier: str | None = None


class GrammarRule(BaseModel):
    """One grammar_rule row as used at runtime."""

    rule_key: str
    lang: str
    kind: str
    concept_tags: list[str]
    doc: dict


class ParsedSegment(BaseModel):
    """A single parsed unit of source text, produced by english_parser or foreign_parser."""

    text: str
    lemma: str | None = None
    part_of_speech: str | None = None


class TranslationRequest(BaseModel):
    source_text: str
    source_lang: str
    target_lang: str
    round_trip: bool = False


class TranslationResult(BaseModel):
    translated_text: str
    direction: str
    is_fallback: bool = False
    fallback_reason: str | None = None
