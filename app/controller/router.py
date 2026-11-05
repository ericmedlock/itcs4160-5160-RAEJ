"""
Direction router and translation pipeline.

A plain conditional (no LLM involved) on the user's explicitly selected
languages:
  - English source (en_to_target) -> app.controller.english_parser (spaCy),
    retrieval, then app.controller.translator.
  - English target (target_to_en, preliminary, SCRUM-130) ->
    app.controller.foreign_parser (whole words), lookup by whole spelling
    (a two-word spelling first, e.g. "lilts mbamb"), then the translator
    with every grammar rule, collision notes included. The LLM works out
    affixes from the rules; affix stripping is SCRUM-112. Prompt v1 only.
  - Neither side English -> an "unsupported_direction" fallback.
Every translation is logged to fact_translation with its direction.

English retrieval, per distinct lemma:
  - nouns, verbs, adjectives, adverbs: exact gloss match, else vector
    lookup (vector_service.semantic_search), else unknown word (fallback);
  - pronouns, possessive determiners, prepositions and conjunctions:
    exact gloss match only (Yopowi prepositions are postpositions);
  - auxiliaries and articles (SKIP_LEMMAS) and all other words: no lookup,
    the grammar rules cover them. An exact match on "will", for example,
    finds the noun 'volition', which would put a wrong word in the prompt.

If a setting is missing, retrieval fails (database or embedding server
down) or the LLM does, the result is a fallback with a fallback_code,
never an exception.
"""

import logging
import time
from contextlib import closing

import psycopg2

from app import db
from app.controller import english_parser, fallback, foreign_parser, translator
from app.controller.fallback import OOVWord
from app.llm.client import get_llm_client
from app.prompting.builder import grammar_format
from app.models.schemas import GrammarRule, Lexeme, ParsedSegment, TranslationRequest, TranslationResult
from app.services import analytics_service, dictionary_service, grammar_service
from app.services.vector_service import semantic_search

logger = logging.getLogger(__name__)

ENGLISH = {"en", "english"}
DIRECTION = "en_to_target"
REVERSE = "target_to_en"
OPEN_CLASS_POS = {"NOUN", "VERB", "ADJ", "ADV"}
EXACT_ONLY_POS = {"PRON", "ADP", "CCONJ", "SCONJ"}
POSSESSIVE_DETERMINERS = {"my", "your", "his", "her", "its", "our", "their"}
SKIP_LEMMAS = {"will", "be", "have", "do", "a", "an", "the"}
MAX_CANDIDATES = 3  # dictionary words per English lemma


def retrieve(segments: list[ParsedSegment], lang: str, conn) -> tuple[list[int], list[OOVWord]]:
    """Lexeme ids to put in the prompt, and the words with no match. See the module docstring."""
    ids, oov, seen = [], [], set()
    for segment in segments:
        lemma = (segment.lemma or segment.text).lower()
        if lemma in SKIP_LEMMAS or lemma in seen:
            continue
        seen.add(lemma)
        pos = segment.part_of_speech
        if pos in OPEN_CLASS_POS:
            # No vector fill: it changes prompt contents and needs its own before/after eval (Sprint 4).
            hits = semantic_search(lemma, lang=lang, conn=conn, top_k=MAX_CANDIDATES, fill_with_vectors=False)
            if not hits:
                oov.append(fallback.handle_no_match(segment.text, "vector"))
            ids += [hit.lexeme_id for hit in hits]
        elif pos in EXACT_ONLY_POS or (pos == "DET" and lemma in POSSESSIVE_DETERMINERS):
            matches = dictionary_service.lookup_by_gloss(lemma, lang=lang, conn=conn)
            ids += [word.lexeme_id for word, _ in matches[:MAX_CANDIDATES]]
    return list(dict.fromkeys(ids)), oov


def retrieve_foreign(segments: list[ParsedSegment], lang: str, conn) -> tuple[list[int], list[OOVWord]]:
    """target_to_en: lexeme ids by whole spelling, and the words with no match.

    A word and the next one are tried together first (two-word spellings,
    e.g. "lilts mbamb"); a match uses up both. Otherwise each distinct word
    is looked up alone. Every match goes in, homographs included.
    """
    ids, oov, seen = [], [], set()
    words = [segment.lemma for segment in segments]
    i = 0
    while i < len(words):
        if i + 1 < len(words):
            pair = dictionary_service.lookup_by_spelling(f"{words[i]} {words[i + 1]}", lang=lang, conn=conn)
            if pair:
                ids += [word.lexeme_id for word in pair]
                i += 2
                continue
        if words[i] not in seen:
            seen.add(words[i])
            matches = dictionary_service.lookup_by_spelling(words[i], lang=lang, conn=conn)
            if matches:
                ids += [word.lexeme_id for word in matches]
            else:
                oov.append(fallback.handle_no_match(words[i], "spelling"))
        i += 1
    return list(dict.fromkeys(ids)), oov


# Database or embedding server down. (A ValueError is a missing or invalid
# setting, e.g. SIMILARITY_THRESHOLD or EMBED_*, and becomes config_error.)
RETRIEVAL_UNAVAILABLE = (psycopg2.Error, db.DatabaseUnavailable, RuntimeError)


def gather(source_text: str, lang: str) -> tuple[list[Lexeme], list[GrammarRule], list[OOVWord]]:
    """The dictionary words and grammar rules for the prompt, and the words with no match."""
    with closing(db.connect()) as conn, conn:
        ids, oov = retrieve(english_parser.parse(source_text), lang, conn)
    words = dictionary_service.get_lexemes_by_ids(ids, lang)
    # Until grammar concept selection (SCRUM-86) exists, send every rule
    # except the collision notes.
    rules = grammar_service.get_rules_except_kind("collision", lang)
    return words, rules, oov


def gather_foreign(source_text: str, lang: str) -> tuple[list[Lexeme], list[GrammarRule], list[OOVWord]]:
    """target_to_en: the dictionary words and grammar rules for the prompt, and the words with no match."""
    with closing(db.connect()) as conn, conn:
        ids, oov = retrieve_foreign(foreign_parser.parse(source_text), lang, conn)
    words = dictionary_service.get_lexemes_by_ids(ids, lang)
    # Every rule, collision notes included: they matter when reading the
    # language (a form that is both an affix and a word).
    rules = grammar_service.get_all_rules(lang)
    return words, rules, oov


def route(request: TranslationRequest, *, prompt_version: str = "v1", llm=None) -> TranslationResult:
    """Translate a request and log it.

    Args:
        request: source text, source language and target language: English
            ("en") on one side and a lang.code on the other.
        prompt_version: "v1" (zero-shot) or "v2" (few-shot); target_to_en: v1 only.
        llm: chat client; defaults to app.llm.client.get_llm_client().

    Returns:
        The TranslationResult; a fallback result (see fallback_code) if
        the direction isn't supported, a setting is missing, retrieval
        fails or the LLM fails.
    """
    if request.source_lang.lower() in ENGLISH:
        direction, lang, collect = DIRECTION, request.target_lang, gather
    elif request.target_lang.lower() in ENGLISH:
        direction, lang, collect = REVERSE, request.source_lang, gather_foreign
    else:
        return fallback.error_result(REVERSE, "Only translation to or from English is supported",
                                     code="unsupported_direction")

    start = time.perf_counter()
    if direction == REVERSE and prompt_version != "v1":
        return fallback.error_result(
            direction, "Configuration error: target_to_en supports prompt v1 only "
                       "(the v2 examples are English -> target)", code="config_error", latency_ms=0)
    try:
        llm = llm or get_llm_client()
        grammar_format()  # fail fast on a bad PROMPT_GRAMMAR_FORMAT
        words, rules, oov = collect(request.source_text, lang)
    except ValueError as exc:
        # The messages name the setting, never its value.
        return fallback.error_result(direction, f"Configuration error: {exc}", code="config_error",
                                     latency_ms=round((time.perf_counter() - start) * 1000))
    except RETRIEVAL_UNAVAILABLE as exc:
        # Exception type only: database errors can name the host.
        return fallback.error_result(direction, f"Retrieval unavailable: {type(exc).__name__}",
                                     code="retrieval_unavailable",
                                     latency_ms=round((time.perf_counter() - start) * 1000))
    run = translator.translate(request.source_text, direction, words, rules, lang=lang,
                               unknown_words=[w.term for w in oov],
                               prompt_version=prompt_version, llm=llm)
    result = run.result.model_copy(update={"latency_ms": round((time.perf_counter() - start) * 1000)})
    try:
        with closing(db.connect()) as conn, conn:
            analytics_service.log_translation(
                conn, lang=lang, provider=run.provider, model_name=run.model,
                prompt_version=run.prompt_version, template_hash=run.template_hash,
                direction=direction, source_text=request.source_text,
                output_text=result.translated_text or None, latency_ms=result.latency_ms,
                tokens_in=run.tokens_in, tokens_out=run.tokens_out, oov_count=len(oov),
            )
    except (psycopg2.Error, ValueError) as exc:
        logger.warning("fact_translation not written: %s", type(exc).__name__)
    return result
