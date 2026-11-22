"""
Shared pydantic models / data classes used across the pipeline.

These are the common data shapes passed between the web layer, controller,
services, and ingestion layers so each component can stay decoupled from
the others' internals.
"""

from pydantic import BaseModel, Field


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
    tag: str | None = None  # English source only: spaCy fine-grained (Penn) tag, e.g. MD for a modal


class TranslationRequest(BaseModel):
    """User-submitted translation request from the web UI."""

    source_text: str
    source_lang: str
    target_lang: str
    round_trip: bool = False


class WordUsed(BaseModel):
    """A dictionary word put in the prompt, with its English gloss (lexeme.raw_english)."""

    spelling: str
    gloss: str


class WordLookup(BaseModel):
    """How retrieval handled one English source word (SCRUM-137 evidence)."""

    word: str
    lemma: str
    pos: str | None = None
    handling: str  # skipped (by design), repeat, exact match, vector match, no match, not looked up
    score: float | None = None  # best similarity, vector matches only
    found: list[str] = []  # spellings of the dictionary words found
    found_display: list[str] = []  # `found` for display: same spelling+POS+gloss merged, homographs labelled
    lexeme_ids: list[int] = Field(default=[], exclude=True)  # the same words by id; for the prompt, not the API


class RuleGiven(BaseModel):
    """A grammar rule put in the prompt, as readable text (SCRUM-137 evidence)."""

    rule_key: str
    kind: str
    source: str  # "Team convention" or "Vulgar Lang grammar"
    text: str


class GoldWord(BaseModel):
    en: str
    yo: str
    gloss: str
    rule: list[str] = []


class GoldReference(BaseModel):
    """The gold-set sentence whose English or Yopowi side matches the source text."""

    id: str
    en: str
    yo: str
    words: list[GoldWord] = []


class TranslationResult(BaseModel):
    """Final translation output, or a fallback/error result."""

    translated_text: str
    direction: str
    is_fallback: bool = False
    fallback_reason: str | None = None
    fallback_code: str | None = None  # why it's a fallback; values in app.controller.fallback
    words_used: list[str] = []  # spellings of the dictionary words put in the prompt
    words: list[WordUsed] = []  # the same words with their English glosses
    words_display: list[str] = []  # `words` for display: same spelling+POS+gloss merged, homographs labelled
    rules_used: list[str] = []  # rule_keys of the grammar rules put in the prompt
    unknown_words: list[str] = []  # lookup_misses + model_flagged, de-duplicated ignoring case
    lookup_misses: list[str] = []  # source words the dictionary/vector lookup found nothing for
    model_flagged: list[str] = []  # words the LLM wrote as [UNK:...] that lookup had not missed
    unverified_words: list[str] = []  # en_to_target rag: output words not from the retrieved words or the grammar forms
    missing_words: list[str] = []  # en_to_target rag: matched English content words none of whose candidates were used
    warnings: list[str] = []  # e.g. the text looks like the other language than the chosen direction
    latency_ms: int | None = None
    lookups: list[WordLookup] = []  # en_to_target: one row per English source word, in order
    rules: list[RuleGiven] = []  # the rules in rules_used, as readable text with their source
    gold: GoldReference | None = None  # the matching gold-set sentence, if any
    mode: str = "rag"  # "rag" or "full" (SCRUM-127): full sends the whole dictionary, so words is empty
    # SCRUM-117: milliseconds per stage: parse, rules (grammar-rule selection), retrieval (word lookup,
    # and the word analysis in target_to_en), prompt, llm, check (hyphen join + output check). None when
    # the request failed before the LLM step.
    timings_ms: dict[str, float] | None = None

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


