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
    prefix/suffix, no allomorph conditions; SCRUM-112 replaces it), at most
    one analysis per word. Then the translator with every grammar rule, collision notes included; the LLM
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
  - pronouns, determiners, interjections, numerals, prepositions and conjunctions:
    exact gloss match only (Yopowi prepositions are postpositions); no
    match is an unknown word, like the open classes;
  - function words (SCRUM-159: auxiliaries, particles, and the SKIP_LEMMAS
    words other than main verbs), dictionary first: a modal (tag MD), a
    particle adverb such as "not" (RB) or an article (DT) gets an exact gloss
    match restricted to the matching dictionary POS (FUNCTION_ENTRY_POS), so
    "can" finds the verb khol but "will" does not find the noun 'volition'.
    A future modal is never looked up when the grammar has a future rule
    (it is the future particle). Tense, aspect and voice auxiliaries and the
    copula (be/have/do as AUX), "to" and possessive 's are not looked up:
    the verb rules and conventions express them. A function word with no
    entry is grammar-handled ("skipped (by design)"), never unknown;
  - all other words: no lookup.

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
from app.prompting.render import FUNCTION_POS, affix_spellings, apply_orthography, spelled_doc
from app.controller.output_check import spellings_in
from app.models.schemas import GrammarRule, Lexeme, ParsedSegment, TranslationRequest, TranslationResult, WordLookup
from app.services import analytics_service, dictionary_service, gold_reference, grammar_service
from app.services.vector_service import semantic_search

logger = logging.getLogger(__name__)

ENGLISH = {"en", "english"}
DIRECTION = "en_to_target"
REVERSE = "target_to_en"
OPEN_CLASS_POS = {"NOUN", "VERB", "ADJ", "ADV"}
EXACT_ONLY_POS = {"PRON", "ADP", "CCONJ", "SCONJ", "DET", "INTJ", "NUM"}
SKIP_LEMMAS = {"will", "be", "have", "do", "a", "an", "the"}
# English fine tag of a function word that is looked up -> the dictionary POS codes its entry may have.
FUNCTION_ENTRY_POS = {"MD": {"v"}, "RB": {"adv"}, "DT": {"det"}}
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


def _function_entries(segment: ParsedSegment, lemma: str, lang: str, conn, rules) -> list:
    """Dictionary entries for a function word (see the module docstring); [] means grammar-handled."""
    allowed = FUNCTION_ENTRY_POS.get(segment.tag)
    if not allowed or segment.part_of_speech == "AUX" and segment.tag != "MD":
        return []
    if lemma in grammar_concepts.FUTURE_AUX and any("future" in rule.concept_tags for rule in rules):
        return []
    matches = dictionary_service.lookup_by_gloss(lemma, lang=lang, conn=conn)
    return [word for word, _ in matches if word.pos_code in allowed][:MAX_CANDIDATES]


def retrieve(segments: list[ParsedSegment], lang: str,
             conn, rules=()) -> tuple[list[int], list[OOVWord], list[WordLookup]]:
    """Lexeme ids to put in the prompt, the words with no match, and how each word was handled.

    See the module docstring. The third value (SCRUM-137) only records the
    decisions made here: one WordLookup per segment, in sentence order.
    """
    ids, oov, seen, lookups = [], [], set(), []
    for segment in segments:
        lemma = (segment.lemma or segment.text).lower()
        pos = segment.part_of_speech
        row = {"word": segment.text, "lemma": lemma, "pos": pos}
        if lemma in seen:
            lookups.append(WordLookup(**row, handling="repeat"))
            continue
        seen.add(lemma)
        if pos in FUNCTION_POS or (lemma in SKIP_LEMMAS and pos != "VERB"):
            entries = _function_entries(segment, lemma, lang, conn, rules)
            ids += [word.lexeme_id for word in entries]
            lookups.append(WordLookup(**row, handling="exact match" if entries else "skipped (by design)",
                                      found=[word.spelling for word in entries],
                                      lexeme_ids=[word.lexeme_id for word in entries]))
            continue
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
                lookups.append(WordLookup(**row, handling="exact match", found=[hit.spelling for hit in hits],
                                          lexeme_ids=[hit.lexeme_id for hit in hits]))
            else:
                lookups.append(WordLookup(**row, handling="vector match", score=max(hit.score for hit in hits),
                                          found=[hit.spelling for hit in hits],
                                          lexeme_ids=[hit.lexeme_id for hit in hits]))
        elif pos in EXACT_ONLY_POS:
            matches = dictionary_service.lookup_by_gloss(lemma, lang=lang, conn=conn)
            ids += [word.lexeme_id for word, _ in matches[:MAX_CANDIDATES]]
            found = [word.spelling for word, _ in matches[:MAX_CANDIDATES]]
            if not found:
                oov.append(fallback.handle_no_match(segment.text, "gloss"))
            lookups.append(WordLookup(**row, handling="exact match" if found else "no match", found=found,
                                      lexeme_ids=[word.lexeme_id for word, _ in matches[:MAX_CANDIDATES]]))
        else:
            lookups.append(WordLookup(**row, handling="not looked up"))
    return list(dict.fromkeys(ids)), oov, lookups


def hyphen_parts(word: str, prefixes: list[str], suffixes: list[str]) -> list[str]:
    """The hyphen-separated parts of `word`, except a first part that is a known prefix or a last part
    that is a known suffix ("cha-inbudn" -> ["inbudn"]: cha is the 1SG prefix, not the word 'nine').

    [] for a word with no hyphen, or with nothing left after dropping the affixes.
    """
    parts = [part for part in word.split("-") if part]
    if "-" not in word or len(parts) < 2:
        return []
    start = 1 if parts[0] in prefixes else 0
    end = len(parts) - 1 if parts[-1] in suffixes else len(parts)
    return parts[start:end]


def stem_candidates(word: str, prefixes: list[str], suffixes: list[str]) -> list[str]:
    """Stems to try for a word, longest first: the word without hyphens minus one known prefix, minus
    one known suffix, or minus one of each. A stripped remainder must be at least MIN_STEM characters
    and must not itself be a known affix ("yudya" minus -dya is the prefix yu-, not the word 'ask').
    """
    bare = word.replace("-", "")
    heads = [bare[len(p):] for p in prefixes if bare.startswith(p)]
    tails = [bare[:-len(s)] for s in suffixes if bare.endswith(s)]
    both = [head[:-len(s)] for head in heads for s in suffixes if head.endswith(s)]
    stems = {stem for stem in heads + tails + both if len(stem) >= MIN_STEM and stem not in (*prefixes, *suffixes)}
    return sorted(stems, key=lambda stem: (-len(stem), stem))


def _split_affixes(word: str, stem: str, prefixes: list[str], suffixes: list[str]) -> set[tuple[str, str]]:
    """The (position, spelling) affixes that `stem` was cut from `word` with (hyphens ignored)."""
    bare = word.replace("-", "")
    for start in range(len(bare) - len(stem) + 1):
        head, tail = bare[:start], bare[start + len(stem):]
        if bare[start:start + len(stem)] == stem and (not head or head in prefixes) and (not tail or tail in suffixes):
            return {affix for affix in (("prefix", head), ("suffix", tail)) if affix[1]}
    return set()


def _affix_rules(rules: list[GrammarRule]) -> dict[tuple[str, str], list[str]]:
    """(position, spelling) -> the keys of the affix rules with that allomorph."""
    table = next((r.doc.get("ipa_to_spelling") for r in rules if r.kind == "orthography"), None) or []
    found: dict[tuple[str, str], list[str]] = {}
    for rule in rules:
        if rule.kind != "affix":
            continue
        for form in rule.doc.get("allomorphs", []):
            if form.get("position") in ("prefix", "suffix") and form.get("ipa"):
                key = (form["position"], apply_orthography(form["ipa"], table))
                found.setdefault(key, []).append(rule.rule_key)
    return found


def analysis_line(word: str, stem: str | None, affixes: set, rule_keys: dict) -> str:
    """`getsendots = ge- [VERB.PRESENT.3SG] + tsend + -ots [DER.NOUN.TO.VERB]`; stem None = unknown stem."""
    def affix(position: str, spelling: str) -> str:
        keys = ", ".join(rule_keys.get((position, spelling), []))
        shown = f"{spelling}-" if position == "prefix" else f"-{spelling}"
        return f"{shown} [{keys}]" if keys else shown
    prefix = [affix("prefix", s) for p, s in affixes if p == "prefix"]
    suffix = [affix("suffix", s) for p, s in affixes if p == "suffix"]
    rest = word.replace("-", "")
    for p, s in affixes:
        rest = rest[len(s):] if p == "prefix" else rest[:-len(s)]
    middle = stem if stem else f'unknown stem "{rest}"'
    return f"{word} = " + " + ".join([*prefix, middle, *suffix])


def retrieve_foreign(segments: list[ParsedSegment], lang: str, conn,
                     rules: list[GrammarRule] = (), used_affixes: set | None = None,
                     analyses: list | None = None) -> tuple[list[int], list[OOVWord]]:
    """target_to_en: lexeme ids by spelling, and the words with no match.

    A word and the next one are tried together first (two-word spellings,
    e.g. "lilts mbamb"); a match uses up both. Otherwise each distinct word
    gets at most one analysis, in this order:
      1. the whole word's spelling;
      2. else the hyphen-separated parts that match (hyphen_parts);
      3. else the single longest stem (stem_candidates: one known prefix
         and/or suffix from `rules` removed, no allomorph conditions;
         SCRUM-112 replaces it) that is a dictionary spelling.
    Every homograph of the chosen spelling goes in; the model chooses. A word
    is unknown only if nothing matched. `used_affixes`, if given, collects the
    (position, spelling) of every affix removed in steps 2 and 3. `analyses`,
    if given, collects one analysis_line per word found in steps 2 and 3, and
    per unknown word that starts with a known prefix (prefix + unknown stem).
    """
    used_affixes = set() if used_affixes is None else used_affixes
    analyses = [] if analyses is None else analyses
    rule_keys = _affix_rules(list(rules))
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
                for part in hyphen_parts(words[i], prefixes, suffixes):
                    matches += dictionary_service.lookup_by_spelling(part, lang=lang, conn=conn)
                if matches:
                    first, *_, last = words[i].split("-")
                    removed = {("prefix", first)} if first in prefixes else set()
                    removed |= {("suffix", last)} if last in suffixes else set()
                    used_affixes.update(removed)
                    analyses.append(analysis_line(words[i], " + ".join(hyphen_parts(words[i], prefixes, suffixes)),
                                                  removed, rule_keys))
            if not matches:
                for stem in stem_candidates(words[i], prefixes, suffixes):
                    matches = dictionary_service.lookup_by_spelling(stem, lang=lang, conn=conn)
                    if matches:
                        removed = _split_affixes(words[i], stem, prefixes, suffixes)
                        used_affixes.update(removed)
                        analyses.append(analysis_line(words[i], stem, removed, rule_keys))
                        break
            if matches:
                ids += [word.lexeme_id for word in matches]
            else:
                oov.append(fallback.handle_no_match(words[i], "spelling"))
                bare = words[i].replace("-", "")
                prefix = next((p for p in prefixes if bare.startswith(p) and len(bare) - len(p) >= MIN_STEM), None)
                if prefix:
                    analyses.append(analysis_line(words[i], None, {("prefix", prefix)}, rule_keys))
        i += 1
    return list(dict.fromkeys(ids)), oov


# Database or embedding server down. (A ValueError is a missing or invalid
# setting, e.g. SIMILARITY_THRESHOLD or EMBED_*, and becomes config_error.)
RETRIEVAL_UNAVAILABLE = (psycopg2.Error, db.DatabaseUnavailable, RuntimeError)


def needs_derivation(lookups: list[WordLookup], words: list[Lexeme]) -> bool:
    """True if an open-class source word had no exact dictionary match or a retrieved word is derived."""
    return (any(l.pos in OPEN_CLASS_POS and l.handling in ("vector match", "no match") for l in lookups)
            or any(word.is_derived for word in words))


def gather(source_text: str, lang: str,
           llm=None) -> tuple[list[Lexeme], list[GrammarRule], list[OOVWord], list[WordLookup]]:
    """The dictionary words and grammar rules for the prompt, the words with no match, and the lookups.

    `llm` is the request's chat client, for select_rules' fallback on an ambiguous verb.
    """
    # Only the rules this sentence needs (SCRUM-136): TYPOLOGY, ORTHOGRAPHY, the
    # derivation rules, and the rules whose concept tags match the sentence (SQL).
    # Selected first: the function-word lookup reads them (a future rule means "will" is not looked up).
    with _timed("rules"):
        rules = grammar_concepts.select_rules(source_text, lang, llm)
    with _timed("parse"):
        segments = english_parser.parse(source_text)
    with _timed("retrieval"):
        with closing(db.connect()) as conn, conn:
            ids, oov, lookups = retrieve(segments, lang, conn, rules)
        words = dictionary_service.get_lexemes_by_ids(ids, lang)
    # Derivation rules only when word formation may be needed: a content word had no exact match, or a
    # retrieved word is itself derived. Otherwise they only invite made-up affixed words.
    with _timed("rules"):
        if not needs_derivation(lookups, words):
            rules = [rule for rule in rules if "derivation" not in rule.concept_tags]
    return words, rules, oov, lookups
    return words, rules, oov, lookups


def gather_foreign(source_text: str, lang: str,
                   llm=None) -> tuple[list[Lexeme], list[GrammarRule], list[OOVWord], list[WordLookup]]:
    """target_to_en: the dictionary words and grammar rules for the prompt, and the words with no match.

    The fourth value is the word analyses for the prompt (analysis_line strings, one per affixed or
    partly analysed word), not WordLookup rows. `llm` is accepted so both gather functions take the
    same call; it isn't used.
    """
    # Every rule is fetched once: the stem finder reads the affix spellings from them. The prompt gets
    # only the rules the analysis points to (select_reverse_rules), or all of them if none does.
    with _timed("rules"):
        rules = grammar_service.get_all_rules(lang)
    with _timed("parse"):
        prefixes, suffixes = affix_spellings(rules)
        letters = {char for text in (*dictionary_service.get_spellings(lang), *prefixes, *suffixes) for char in text}
        segments = foreign_parser.parse(source_text, letters)
    used, analyses = set(), []
    # The word analysis lines are built inside retrieve_foreign, so they count as retrieval.
    with _timed("retrieval"):
        with closing(db.connect()) as conn, conn:
            ids, oov = retrieve_foreign(segments, lang, conn, rules, used, analyses)
        words = dictionary_service.get_lexemes_by_ids(ids, lang)
    with _timed("rules"):
        chosen = select_reverse_rules(rules, [s.lemma for s in segments], used)
    return words, chosen, oov, analyses


REVERSE_ALWAYS_KINDS = ("typology", "orthography", "convention")


def select_reverse_rules(rules: list[GrammarRule], tokens: list[str], used_affixes: set) -> list[GrammarRule]:
    """target_to_en rules from the stem analysis: TYPOLOGY, ORTHOGRAPHY and the conventions, plus each
    affix rule with a removed affix (same spelling and position), each other rule (particles, pronoun
    and possessive sets) one of whose spelled forms is a word of the sentence, and each collision note
    for such an affix or word. All rules if nothing but the always-sent kinds matched."""
    table = next((r.doc.get("ipa_to_spelling") for r in rules if r.kind == "orthography"), None) or []
    words = {token.lower() for token in tokens}
    affixes = {spelling for _, spelling in used_affixes}
    chosen = []
    for rule in rules:
        if rule.kind in REVERSE_ALWAYS_KINDS:
            chosen.append(rule)
        elif rule.kind == "collision":
            if apply_orthography(rule.doc.get("ipa", ""), table) in words | affixes:
                chosen.append(rule)
        elif rule.kind == "affix":
            forms = {(f.get("position"), apply_orthography(f["ipa"], table))
                     for f in rule.doc.get("allomorphs", []) if f.get("ipa")}
            if forms & used_affixes:
                chosen.append(rule)
        elif {form.strip("-").lower() for form in spellings_in(spelled_doc(rule, table))} & words:
            chosen.append(rule)
    if all(rule.kind in REVERSE_ALWAYS_KINDS for rule in chosen):
        return rules
    return chosen


def gather_full(source_text: str, lang: str,
                llm=None) -> tuple[list[Lexeme], list[GrammarRule], list[OOVWord], list[WordLookup]]:
    """mode="full": no retrieval. Every rule (for rules_used; the prompt renders them itself), no words."""
    with _timed("rules"):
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
        fails, the LLM fails or the text has no letters or digits.
    """
    if request.source_lang.lower() in ENGLISH:
        direction, lang, collect = DIRECTION, request.target_lang, gather
    elif request.target_lang.lower() in ENGLISH:
        direction, lang, collect = REVERSE, request.source_lang, gather_foreign
    else:
        return fallback.error_result(REVERSE, "Only translation to or from English is supported",
                                     code="unsupported_direction")

    start = time.perf_counter()
    if not any(char.isalnum() for char in request.source_text):  # e.g. "?!...": nothing for the LLM
        return fallback.error_result(direction, "Nothing to translate: enter some words.",
                                     code="no_words", latency_ms=0)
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
                               lookups=lookups if direction == DIRECTION else None,
                               analyses=lookups if direction == REVERSE else None,
                               prompt_version=prompt_version, mode=mode, llm=llm)
    timings = {stage: round(stage_ms.get(stage, 0.0), 1) for stage in ("parse", "rules", "retrieval")}
    timings.update(prompt=round(run.prompt_ms, 1), llm=round(run.llm_ms, 1), check=round(run.check_ms, 1))
    result = run.result.model_copy(update={"latency_ms": round((time.perf_counter() - start) * 1000),
                                           "lookups": lookups if direction == DIRECTION else [],
                                           "gold": gold_reference.find(request.source_text),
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
