"""
Direction router and translation pipeline.

A plain conditional (no LLM involved) on the user's explicitly selected
languages:
  - English source (en_to_target) -> app.controller.english_parser (spaCy),
    retrieval, then app.controller.translator.
  - English target (target_to_en, preliminary, SCRUM-130) ->
    app.controller.foreign_parser (whole words), lookup by whole spelling
    (a two-word spelling first, e.g. "lilts mbamb"); a word with no match
    gets candidate stems (SCRUM-131: crude stem finder: hyphen split + one
    prefix/suffix, no allomorph conditions; SCRUM-112 replaces it). Then the
    translator with every grammar rule, collision notes included; the LLM
    picks among the candidates. Prompt v1 only.
  - Neither side English -> an "unsupported_direction" fallback.
Every translation is logged to fact_translation with its direction.

mode="full" (SCRUM-127, the full-context baseline), either direction: no
parsing and no word retrieval; the prompt holds the whole dictionary and
every grammar rule (app.prompting.render.render_full_context), with the same
template and instructions as RAG. Logged with retrieval_enabled = FALSE.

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
from contextlib import closing, contextmanager
from contextvars import ContextVar

import psycopg2

from app import db
from app.controller import english_parser, fallback, foreign_parser, grammar_concepts, translator
from app.controller.fallback import OOVWord
from app.llm.client import get_llm_client
from app.prompting.builder import grammar_format
from app.prompting.render import apply_orthography
from app.models.schemas import GrammarRule, Lexeme, ParsedSegment, TranslationRequest, TranslationResult, WordLookup
from app.services import analytics_service, dictionary_service, gold_reference, grammar_service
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
MIN_STEM = 2  # shortest stem accepted after stripping an affix

# SCRUM-117: milliseconds per stage for the request route() is handling. The
# gather functions add "parse" and "retrieval" here, so their signatures stay the same.
_stage_ms: ContextVar[dict | None] = ContextVar("stage_ms", default=None)


@contextmanager
def _timed(stage: str):
    """Add the time spent in the block to `stage` of the current request, if route() is timing one."""
    start = time.perf_counter()
    try:
        yield
    finally:
        timings = _stage_ms.get()
        if timings is not None:
            timings[stage] = timings.get(stage, 0.0) + (time.perf_counter() - start) * 1000


def retrieve(segments: list[ParsedSegment], lang: str,
             conn) -> tuple[list[int], list[OOVWord], list[WordLookup]]:
    """Lexeme ids to put in the prompt, the words with no match, and how each word was handled.

    See the module docstring. The third value (SCRUM-137) only records the
    decisions made here: one WordLookup per segment, in sentence order.
    """
    ids, oov, seen, lookups = [], [], set(), []
    for segment in segments:
        lemma = (segment.lemma or segment.text).lower()
        pos = segment.part_of_speech
        row = {"word": segment.text, "lemma": lemma, "pos": pos}
        if lemma in SKIP_LEMMAS or lemma in seen:
            lookups.append(WordLookup(**row, handling="skipped (by design)" if lemma in SKIP_LEMMAS else "repeat"))
            continue
        seen.add(lemma)
        if pos in OPEN_CLASS_POS:
            # No vector fill: it changes prompt contents and needs its own before/after eval (Sprint 4).
            hits = semantic_search(lemma, lang=lang, conn=conn, top_k=MAX_CANDIDATES, fill_with_vectors=False)
            if not hits:
                oov.append(fallback.handle_no_match(segment.text, "vector"))
            ids += [hit.lexeme_id for hit in hits]
            # "Every hit scores 1.0" means exact: with fill_with_vectors=False, semantic_search returns
            # the exact gloss matches alone (score 1.0) or, if there are none, vector matches alone.
            if not hits:
                lookups.append(WordLookup(**row, handling="no match"))
            elif all(hit.score == 1.0 for hit in hits):
                lookups.append(WordLookup(**row, handling="exact match", found=[hit.spelling for hit in hits]))
            else:
                lookups.append(WordLookup(**row, handling="vector match", score=max(hit.score for hit in hits),
                                          found=[hit.spelling for hit in hits]))
        elif pos in EXACT_ONLY_POS or (pos == "DET" and lemma in POSSESSIVE_DETERMINERS):
            matches = dictionary_service.lookup_by_gloss(lemma, lang=lang, conn=conn)
            ids += [word.lexeme_id for word, _ in matches[:MAX_CANDIDATES]]
            found = [word.spelling for word, _ in matches[:MAX_CANDIDATES]]
            lookups.append(WordLookup(**row, handling="exact match" if found else "no match", found=found))
        else:
            lookups.append(WordLookup(**row, handling="not looked up"))
    return list(dict.fromkeys(ids)), oov, lookups


def affix_spellings(rules: list[GrammarRule]) -> tuple[list[str], list[str]]:
    """Prefix and suffix spellings from the affix and particle rules, longest first.

    Every allomorph (and a top-level ipa/position, if a doc has one) whose
    position is "prefix" or "suffix", IPA converted with the ORTHOGRAPHY
    rule's table. Allomorph conditions (#V / V#) are ignored (SCRUM-112).
    """
    table = next((r.doc.get("ipa_to_spelling", []) for r in rules if r.kind == "orthography"), [])
    found = {"prefix": set(), "suffix": set()}
    for rule in rules:
        if rule.kind not in ("affix", "particle"):
            continue
        for form in [*rule.doc.get("allomorphs", []), rule.doc]:
            if form.get("position") in found and form.get("ipa"):
                found[form["position"]].add(apply_orthography(form["ipa"], table))
    order = lambda forms: sorted(forms, key=lambda s: (-len(s), s))  # noqa: E731 - determinism only
    return order(found["prefix"]), order(found["suffix"])


def stem_candidates(word: str, prefixes: list[str], suffixes: list[str]) -> list[str]:
    """Spellings to try for a word with no whole-spelling match.

    The hyphen-separated parts, except a first part that is a known prefix
    or a last part that is a known suffix ("cha-inbudn" -> "inbudn": cha is
    the 1SG prefix, not the word 'nine'); then the word without hyphens
    minus one prefix, minus one suffix, and minus one of each; a stripped
    remainder must be at least MIN_STEM characters.
    """
    parts = [part for part in word.split("-") if part] if "-" in word else []
    if len(parts) >= 2:
        start = 1 if parts[0] in prefixes else 0
        end = len(parts) - 1 if parts[-1] in suffixes else len(parts)
        parts = parts[start:end]
    candidates = parts
    bare = word.replace("-", "")
    heads = [bare[len(p):] for p in prefixes if bare.startswith(p)]
    tails = [bare[:-len(s)] for s in suffixes if bare.endswith(s)]
    both = [head[:-len(s)] for head in heads for s in suffixes if head.endswith(s)]
    candidates += [stem for stem in heads + tails + both if len(stem) >= MIN_STEM]
    return list(dict.fromkeys(candidates))


def retrieve_foreign(segments: list[ParsedSegment], lang: str, conn,
                     rules: list[GrammarRule] = ()) -> tuple[list[int], list[OOVWord]]:
    """target_to_en: lexeme ids by spelling, and the words with no match.

    A word and the next one are tried together first (two-word spellings,
    e.g. "lilts mbamb"); a match uses up both. Otherwise each distinct word
    is looked up alone. A word with no whole-spelling match gets candidate
    stems (stem_candidates, affixes from `rules`): crude stem finder: hyphen
    split + one prefix/suffix, no allomorph conditions; SCRUM-112 replaces
    it. Every match goes in, homographs and all candidate stems included;
    the model chooses. A word is unknown only if nothing matched.
    """
    prefixes, suffixes = affix_spellings(list(rules))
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
            if not matches:
                for stem in stem_candidates(words[i], prefixes, suffixes):
                    matches += dictionary_service.lookup_by_spelling(stem, lang=lang, conn=conn)
            if matches:
                ids += [word.lexeme_id for word in matches]
            else:
                oov.append(fallback.handle_no_match(words[i], "spelling"))
        i += 1
    return list(dict.fromkeys(ids)), oov


# Database or embedding server down. (A ValueError is a missing or invalid
# setting, e.g. SIMILARITY_THRESHOLD or EMBED_*, and becomes config_error.)
RETRIEVAL_UNAVAILABLE = (psycopg2.Error, db.DatabaseUnavailable, RuntimeError)


def gather(source_text: str, lang: str,
           llm=None) -> tuple[list[Lexeme], list[GrammarRule], list[OOVWord], list[WordLookup]]:
    """The dictionary words and grammar rules for the prompt, the words with no match, and the lookups.

    `llm` is the request's chat client, for select_rules' fallback on an ambiguous verb.
    """
    with _timed("parse"):
        segments = english_parser.parse(source_text)
    with _timed("retrieval"):
        with closing(db.connect()) as conn, conn:
            ids, oov, lookups = retrieve(segments, lang, conn)
        words = dictionary_service.get_lexemes_by_ids(ids, lang)
        # Only the rules this sentence needs (SCRUM-136): TYPOLOGY, ORTHOGRAPHY, the
        # derivation rules, and the rules whose concept tags match the sentence (SQL).
        rules = grammar_concepts.select_rules(source_text, lang, llm)
    return words, rules, oov, lookups


def gather_foreign(source_text: str, lang: str,
                   llm=None) -> tuple[list[Lexeme], list[GrammarRule], list[OOVWord], list[WordLookup]]:
    """target_to_en: the dictionary words and grammar rules for the prompt, and the words with no match.

    No per-word lookup rows in this direction (the fourth value is empty). `llm` is
    accepted so both gather functions take the same call; it isn't used.
    """
    # Every rule, collision notes included: they matter when reading the
    # language (a form that is both an affix and a word). Fetched once; the
    # stem finder reads the affix spellings from them.
    with _timed("parse"):
        segments = foreign_parser.parse(source_text)
    with _timed("retrieval"):
        rules = grammar_service.get_all_rules(lang)
        with closing(db.connect()) as conn, conn:
            ids, oov = retrieve_foreign(segments, lang, conn, rules)
        words = dictionary_service.get_lexemes_by_ids(ids, lang)
    return words, rules, oov, []


def gather_full(source_text: str, lang: str,
                llm=None) -> tuple[list[Lexeme], list[GrammarRule], list[OOVWord], list[WordLookup]]:
    """mode="full": no retrieval. Every rule (for rules_used; the prompt renders them itself), no words."""
    return [], grammar_service.get_all_rules(lang), [], []


MODES = ("rag", "full")


def route(request: TranslationRequest, *, prompt_version: str = "v1", mode: str = "rag",
          llm=None) -> TranslationResult:
    """Translate a request and log it.

    Args:
        request: source text, source language and target language: English
            ("en") on one side and a lang.code on the other.
        prompt_version: "v1" (zero-shot) or "v2" (few-shot); target_to_en: v1 only.
        mode: "rag" (default) or "full" (whole dictionary and grammar in the prompt).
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
    if mode not in MODES:
        return fallback.error_result(direction, "Configuration error: mode must be rag or full",
                                     code="config_error", latency_ms=0)
    if mode == "full":
        collect = gather_full
    if direction == REVERSE and prompt_version != "v1":
        return fallback.error_result(
            direction, "Configuration error: target_to_en supports prompt v1 only "
                       "(the v2 examples are English -> target)", code="config_error", latency_ms=0)
    stage_ms = {}
    token = _stage_ms.set(stage_ms)
    try:
        llm = llm or get_llm_client()
        grammar_format()  # fail fast on a bad PROMPT_GRAMMAR_FORMAT
        words, rules, oov, lookups = collect(request.source_text, lang, llm)
    except ValueError as exc:
        # The messages name the setting, never its value.
        return fallback.error_result(direction, f"Configuration error: {exc}", code="config_error",
                                     latency_ms=round((time.perf_counter() - start) * 1000))
    except RETRIEVAL_UNAVAILABLE as exc:
        # Exception type only: database errors can name the host.
        return fallback.error_result(direction, f"Retrieval unavailable: {type(exc).__name__}",
                                     code="retrieval_unavailable",
                                     latency_ms=round((time.perf_counter() - start) * 1000))
    finally:
        _stage_ms.reset(token)
    run = translator.translate(request.source_text, direction, words, rules, lang=lang,
                               unknown_words=[w.term for w in oov],
                               prompt_version=prompt_version, mode=mode, llm=llm)
    timings = {stage: round(stage_ms.get(stage, 0.0), 1) for stage in ("parse", "retrieval")}
    timings.update(prompt=round(run.prompt_ms, 1), llm=round(run.llm_ms, 1))
    result = run.result.model_copy(update={"latency_ms": round((time.perf_counter() - start) * 1000),
                                           "lookups": lookups, "gold": gold_reference.find(request.source_text),
                                           "timings_ms": timings})
    try:
        with closing(db.connect()) as conn, conn:
            analytics_service.log_translation(
                conn, lang=lang, provider=run.provider, model_name=run.model,
                prompt_version=run.prompt_version, template_hash=run.template_hash,
                direction=direction, source_text=request.source_text,
                output_text=result.translated_text or None, latency_ms=result.latency_ms,
                tokens_in=run.tokens_in, tokens_out=run.tokens_out, oov_count=len(oov),
                retrieval_enabled=mode == "rag",
            )
    except (psycopg2.Error, ValueError) as exc:
        logger.warning("fact_translation not written: %s", type(exc).__name__)
    return result
