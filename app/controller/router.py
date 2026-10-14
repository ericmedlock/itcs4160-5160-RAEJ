"""Direction router and the translation engine.

English source -> English parser (spaCy) -> retrieval -> LLM.
Target source  -> foreign parser (affix analysis) -> LLM.
round_trip runs the forward translation, then translates the result back.

Grammar is read from Postgres per request through a grammar source (app.grammar.SqlGrammarSource):
rules_for() for the English -> target prompt, grammar() once per request for the target-language parser.
"""

import time
from dataclasses import dataclass, field

from app.controller import english_parser, foreign_parser
from app.controller.fallback import OOVWord
from app.controller.retrieval import Retrieval, RetrievedEntry, retrieve
from app.controller.translator import PROMPT_VERSION, build_messages, translate
from app.grammar import Grammar
from app.models.schemas import TranslationRequest
from app.registry import LanguageRegistry
from app.services.vector_service import DEFAULT_THRESHOLD

TO_ENGLISH_BASE_RULES = ("TYPOLOGY", "ORTHOGRAPHY", "PRON.SET", "POSS.DET.SET")


class NoKnownWordsError(Exception):
    """Every English word was out of vocabulary, so there is nothing for the LLM to translate from."""

    def __init__(self, oov: list[OOVWord]):
        super().__init__("none of the words are in the dictionary")
        self.oov = oov


@dataclass
class StepResult:
    translation: str
    notes: str
    attempts: int
    rule_keys: list[str]
    rule_texts: dict[str, str] = field(default_factory=dict)
    entries: list[RetrievedEntry] = field(default_factory=list)
    oov: list[OOVWord] = field(default_factory=list)
    timings: dict[str, int] = field(default_factory=dict)
    tokens_in: int = 0
    tokens_out: int = 0


@dataclass
class TranslationOutcome:
    direction: str
    source_text: str
    translation: str
    notes: str
    back_translation: str | None
    back_notes: str | None
    entries: list[RetrievedEntry]
    oov: list[OOVWord]
    rules_used: list[str]
    rule_texts: dict[str, str]
    analyses: foreign_parser.ForeignParse | None
    retrieval_enabled: bool
    model: str
    prompt_version: str
    attempts: int
    timings: dict[str, int]
    tokens_in: int = 0
    tokens_out: int = 0


def _ms(started: float) -> int:
    return int(round((time.perf_counter() - started) * 1000))


class TranslationEngine:
    def __init__(self, registry: LanguageRegistry, llm, vector=None, threshold: float = DEFAULT_THRESHOLD, *, grammar):
        self.registry, self.llm, self.vector, self.threshold = registry, llm, vector, threshold
        self.grammar_source = grammar

    def direction(self, source_lang: str, target_lang: str) -> str:
        code = self.registry.code
        if source_lang == "en" and target_lang == code:
            return "en_to_target"
        if source_lang == code and target_lang == "en":
            return "target_to_en"
        raise ValueError(f"unsupported language pair {source_lang!r} -> {target_lang!r}; supported: en <-> {code}")

    def _call_llm(self, messages):
        started = time.perf_counter()
        result = translate(self.llm, messages)
        usage = getattr(self.llm, "last_usage", None) or {}
        return result, _ms(started), usage.get("input_tokens", 0) or 0, usage.get("output_tokens", 0) or 0

    def _to_target(self, text: str, retrieval_enabled: bool, grammar: Grammar) -> StepResult:
        started = time.perf_counter()
        parse = english_parser.parse(text, known_glosses=self.registry.lexicon.by_gloss)
        parse_ms = _ms(started)
        started = time.perf_counter()
        found = retrieve(parse.items, self.registry, self.vector, self.threshold) if retrieval_enabled else Retrieval()
        retrieve_ms = _ms(started)
        if retrieval_enabled and parse.items and not found.entries:
            raise NoKnownWordsError(found.oov)
        rules = self.grammar_source.rules_for(parse.tag_groups)
        rule_texts = {r.rule_key: grammar.render_one(r) for r in rules}
        messages = build_messages("en_to_target", text, self.registry.name, "\n".join(rule_texts.values()),
                                  found.entries, found.oov, retrieval_enabled=retrieval_enabled)
        result, llm_ms, tokens_in, tokens_out = self._call_llm(messages)
        return StepResult(result.translation, result.notes, result.attempts, list(rule_texts), rule_texts, found.entries, found.oov,
                          {"parse_ms": parse_ms, "retrieve_ms": retrieve_ms, "llm_ms": llm_ms}, tokens_in, tokens_out)

    def _to_english(self, text: str, grammar: Grammar, analyses: foreign_parser.ForeignParse | None = None) -> tuple[StepResult, foreign_parser.ForeignParse]:
        started = time.perf_counter()
        analyses = analyses or foreign_parser.parse(text, self.registry, grammar)
        parse_ms = _ms(started)
        keys = sorted(set(analyses.rule_keys) | {k for k in TO_ENGLISH_BASE_RULES if k in grammar.rules})
        rule_texts = {k: grammar.render_one(grammar.rules[k]) for k in keys}
        messages = build_messages("target_to_en", text, self.registry.name, "\n".join(rule_texts.values()),
                                  analyses_text=foreign_parser.format_analyses(analyses, self.registry))
        result, llm_ms, tokens_in, tokens_out = self._call_llm(messages)
        step = StepResult(result.translation, result.notes, result.attempts, keys, rule_texts,
                          timings={"parse_ms": parse_ms, "retrieve_ms": 0, "llm_ms": llm_ms}, tokens_in=tokens_in, tokens_out=tokens_out)
        return step, analyses

    def translate(self, text: str, source_lang: str, target_lang: str, round_trip: bool = False, retrieval: bool = True) -> TranslationOutcome:
        direction = self.direction(source_lang, target_lang)
        if not text or not text.strip():
            raise ValueError("Please enter some text to translate.")
        started = time.perf_counter()
        grammar = self.grammar_source.grammar()  # read from Postgres for this request only
        back: StepResult | None = None
        if direction == "en_to_target":
            forward = self._to_target(text, retrieval, grammar)
            analyses = foreign_parser.parse(forward.translation, self.registry, grammar)
            if round_trip:
                back, _ = self._to_english(forward.translation, grammar, analyses)
        else:
            forward, analyses = self._to_english(text, grammar)
            if round_trip:
                back = self._to_target(forward.translation, retrieval, grammar)
        timings = dict(forward.timings)
        timings["back_ms"] = sum(back.timings.values()) if back else 0
        timings["total_ms"] = _ms(started)
        return TranslationOutcome(
            direction=direction, source_text=text, translation=forward.translation, notes=forward.notes,
            back_translation=back.translation if back else None, back_notes=back.notes if back else None,
            entries=forward.entries, oov=forward.oov, rules_used=forward.rule_keys, rule_texts=forward.rule_texts, analyses=analyses,
            retrieval_enabled=retrieval, model=getattr(self.llm, "model", "unknown"), prompt_version=PROMPT_VERSION,
            attempts=forward.attempts + (back.attempts if back else 0), timings=timings,
            tokens_in=forward.tokens_in + (back.tokens_in if back else 0), tokens_out=forward.tokens_out + (back.tokens_out if back else 0),
        )


def route(request: TranslationRequest, engine: TranslationEngine) -> TranslationOutcome:
    return engine.translate(request.source_text, request.source_lang, request.target_lang, round_trip=request.round_trip)
