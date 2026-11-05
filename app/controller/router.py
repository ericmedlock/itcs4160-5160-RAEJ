"""
Direction router and English -> target pipeline.

A plain conditional (no LLM involved) on the user's explicitly selected
source language:
  - English source -> app.controller.english_parser (spaCy), retrieval,
    then app.controller.translator. Every call is logged to fact_translation.
  - Foreign-language source -> not built yet (SCRUM-112); returns a
    fallback result.

Retrieval, per distinct lemma:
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
from app.controller import english_parser, fallback, translator
from app.controller.fallback import OOVWord
from app.llm.client import get_llm_client
from app.prompting.builder import grammar_format
from app.models.schemas import GrammarRule, Lexeme, ParsedSegment, TranslationRequest, TranslationResult
from app.services import analytics_service, dictionary_service, grammar_service
from app.services.vector_service import semantic_search

logger = logging.getLogger(__name__)

ENGLISH = {"en", "english"}
DIRECTION = "en_to_target"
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


def route(request: TranslationRequest, *, prompt_version: str = "v1", llm=None) -> TranslationResult:
    """Translate a request and log it.

    Args:
        request: source text, source language and target language (lang.code).
        prompt_version: "v1" (zero-shot) or "v2" (few-shot).
        llm: chat client; defaults to app.llm.client.get_llm_client().

    Returns:
        The TranslationResult; a fallback result (see fallback_code) if
        the direction isn't supported, a setting is missing, retrieval
        fails or the LLM fails.
    """
    if request.source_lang.lower() not in ENGLISH:
        return fallback.error_result("target_to_en", "Translating into English is not built yet (SCRUM-112)",
                                     code="unsupported_direction")

    start = time.perf_counter()
    lang = request.target_lang
    try:
        llm = llm or get_llm_client()
        grammar_format()  # fail fast on a bad PROMPT_GRAMMAR_FORMAT
        words, rules, oov = gather(request.source_text, lang)
    except ValueError as exc:
        # The messages name the setting, never its value.
        return fallback.error_result(DIRECTION, f"Configuration error: {exc}", code="config_error",
                                     latency_ms=round((time.perf_counter() - start) * 1000))
    except RETRIEVAL_UNAVAILABLE as exc:
        # Exception type only: database errors can name the host.
        return fallback.error_result(DIRECTION, f"Retrieval unavailable: {type(exc).__name__}",
                                     code="retrieval_unavailable",
                                     latency_ms=round((time.perf_counter() - start) * 1000))
    run = translator.translate(request.source_text, DIRECTION, words, rules, lang=lang,
                               unknown_words=[w.term for w in oov],
                               prompt_version=prompt_version, llm=llm)
    result = run.result.model_copy(update={"latency_ms": round((time.perf_counter() - start) * 1000)})
    try:
        with closing(db.connect()) as conn, conn:
            analytics_service.log_translation(
                conn, lang=lang, provider=run.provider, model_name=run.model,
                prompt_version=run.prompt_version, template_hash=run.template_hash,
                direction=DIRECTION, source_text=request.source_text,
                output_text=result.translated_text or None, latency_ms=result.latency_ms,
                tokens_in=run.tokens_in, tokens_out=run.tokens_out, oov_count=len(oov),
            )
    except (psycopg2.Error, ValueError) as exc:
        logger.warning("fact_translation not written: %s", type(exc).__name__)
    return result
