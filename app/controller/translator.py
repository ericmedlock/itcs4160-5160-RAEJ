"""
Main Translator (LLM).

Builds the prompt (app.prompting.builder): mode="rag" from the retrieved
dictionary words and grammar rules, or mode="full" (SCRUM-127) from the
whole dictionary and grammar of the language. Calls the configured LLM
backend (app.llm.client) and parses its JSON answer
{"translation", "unknown_words", "notes"}. This is the final step in the
runtime pipeline, after parsing and retrieval.
"""

import json
import os
import time
from dataclasses import dataclass

from langchain_core.messages import AIMessage, HumanMessage

from app.controller import fallback
from app.controller.output_check import check_output, join_affix_hyphens, tag_unknown_words
from app.llm.base import LLMClient, LLMError, LLMRejected
from app.llm.client import get_llm_client
from app.models.schemas import GrammarRule, Lexeme, RuleGiven, TranslationResult, WordUsed
from app.prompting.builder import build_prompt
from app.prompting.render import entry_labels, render_rule_text

# One retry on a reply that isn't the JSON the prompt asks for, or whose translation is empty.
MAX_ATTEMPTS = 2


@dataclass(frozen=True)
class TranslationRun:
    """A TranslationResult plus what the analytics log needs about the LLM call."""

    result: TranslationResult
    prompt_version: str
    template_hash: str
    provider: str
    model: str
    tokens_in: int | None
    tokens_out: int | None
    prompt_ms: float = 0.0  # building the prompt (SCRUM-117 timing breakdown)
    llm_ms: float = 0.0  # the LLM calls, retries included
    check_ms: float = 0.0  # hyphen join + output check


CURLY_DOUBLE_QUOTES = ("\u201d", "\u201c")


def parse_reply(text: str) -> dict | None:
    """The reply as a dict with a string "translation", or None if it isn't valid.

    Tolerates a ```json fence and text around the JSON object, and one repair: a curly double quote
    (U+201D or U+201C) closing the last string right before the closing brace, e.g. `...them.”}`.
    """
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        return None
    candidate = text[start:end + 1]
    try:
        reply = json.loads(candidate)
    except json.JSONDecodeError:
        if len(candidate) < 2 or candidate[-2] not in CURLY_DOUBLE_QUOTES:
            return None
        try:
            reply = json.loads(candidate[:-2] + '"}')
        except json.JSONDecodeError:
            return None
    if not isinstance(reply, dict) or not isinstance(reply.get("translation"), str):
        return None
    return reply


def rules_given(rules: list[GrammarRule]) -> list[RuleGiven]:
    """The rules as readable text with their source (SCRUM-137); the same rules as rules_used.

    The spelling table is the ORTHOGRAPHY rule's, as in render_grammar.
    """
    table = next((r.doc.get("ipa_to_spelling") for r in rules if r.kind == "orthography"), None) or []
    return [RuleGiven(rule_key=r.rule_key, kind=r.kind,
                      source="Team convention" if r.kind == "convention" else "Vulgar Lang grammar",
                      text=render_rule_text(r, table)) for r in rules]


def _merge_unique(*groups: list[str]) -> list[str]:
    """The words of every group in order, each once (case-insensitive; the first spelling is kept)."""
    seen, merged = set(), []
    for word in (w for group in groups for w in group):
        if word.casefold() not in seen:
            seen.add(word.casefold())
            merged.append(word)
    return merged


def retry_enabled() -> bool:
    """OUTPUT_CHECK_RETRY: true/1/yes/on retries once when the output check finds a problem (default off)."""
    return os.environ.get("OUTPUT_CHECK_RETRY", "").strip().lower() in ("1", "true", "yes", "on")


def retry_message(check) -> str:
    parts = []
    if check.unverified_words:
        parts.append("these words are not in the dictionary or the grammar rules: " + ", ".join(check.unverified_words))
    if check.missing_words:
        parts.append("you left out the translation of: " + ", ".join(check.missing_words))
    return ("Check your translation: " + "; ".join(parts) + ". Translate again using only the dictionary words "
            "and grammar affixes provided, translate every English content word, and reply with the same JSON.")


def _add_tokens(total: int | None, count: int | None) -> int | None:
    return total if count is None else (total or 0) + count


def translate(
    source_text: str,
    direction: str,
    words: list[Lexeme],
    grammar_rules: list[GrammarRule],
    *,
    lang: str,
    unknown_words: list[str] = (),
    prompt_version: str = "v1",
    mode: str = "rag",
    lookups: list | None = None,
    analyses: list[str] | None = None,
    llm: LLMClient | None = None,
) -> TranslationRun:
    """Generate a translation using the main LLM.

    Args:
        source_text: original input text.
        direction: translation direction flag, e.g. "en_to_target".
        words: retrieved dictionary words (dictionary_service.get_lexemes_by_ids).
        grammar_rules: grammar rules to put in the prompt.
        lang: target lang.code, e.g. "yopowi".
        unknown_words: source words retrieval couldn't match.
        prompt_version: "v1" (zero-shot) or "v2" (few-shot).
        mode: "rag" (the prompt holds `words` and `grammar_rules`) or "full"
            (it holds the whole dictionary and grammar; `words` is ignored
            and `grammar_rules` only fills rules_used / rules).
        analyses: target_to_en, rag: router.analysis_line strings (affixed words), shown to the model.
        lookups: en_to_target, rag: how each English word was handled (WordLookup rows);
            given, the dictionary is grouped by English word (see build_prompt).
        llm: chat client; defaults to get_llm_client().

    Returns:
        The run; its result is a fallback (is_fallback=True, empty
        translation) if the LLM can't be reached or its reply is not
        valid JSON after one retry.
    """
    llm = llm or get_llm_client()
    start = time.perf_counter()
    bundle = build_prompt(source_text, direction, mode, lang,
                          words=words, rules=grammar_rules, prompt_version=prompt_version, lookups=lookups,
                          analyses=analyses)
    llm_ms = check_ms = 0.0
    if mode == "full":
        words = []  # the whole dictionary is in the prompt; not listed word by word
    by_id = {w.lexeme_id: w for w in words}
    for lookup in lookups or []:
        lookup.found_display = entry_labels([(w.spelling, w.pos_code, w.raw_english)
                                             for w in (by_id[i] for i in lookup.lexeme_ids if i in by_id)])
    used = {
        "words_used": [w.spelling for w in words],
        "words": [WordUsed(spelling=w.spelling, gloss=w.raw_english) for w in words],
        "words_display": entry_labels([(w.spelling, w.pos_code, w.raw_english) for w in words], gloss_arrow=True),
        "rules_used": [r.rule_key for r in grammar_rules],
        "rules": rules_given(grammar_rules),
        "unknown_words": _merge_unique(unknown_words),
        "lookup_misses": _merge_unique(unknown_words),
        "mode": mode,
    }
    model, tokens_in, tokens_out = llm.model, None, None
    prompt_ms = (time.perf_counter() - start) * 1000  # build_prompt plus the display fields above

    def run(result: TranslationResult) -> TranslationRun:
        return TranslationRun(result, prompt_version, bundle.template_hash,
                              llm.provider, model, tokens_in, tokens_out, prompt_ms, llm_ms, check_ms)

    for _ in range(MAX_ATTEMPTS):
        start = time.perf_counter()
        try:
            reply = llm.generate(bundle.messages)
        except LLMRejected as exc:
            llm_ms += (time.perf_counter() - start) * 1000
            return run(fallback.error_result(direction, f"LLM rejected the request: {exc}", code="llm_rejected", **used))
        except LLMError as exc:
            llm_ms += (time.perf_counter() - start) * 1000
            return run(fallback.error_result(direction, f"LLM unavailable: {exc}", code="llm_unavailable", **used))
        llm_ms += (time.perf_counter() - start) * 1000
        model = reply.model
        tokens_in = _add_tokens(tokens_in, reply.tokens_in)
        tokens_out = _add_tokens(tokens_out, reply.tokens_out)
        parsed = parse_reply(reply.text)
        empty = parsed is not None and not parsed["translation"].strip()
        if parsed is not None and not empty:
            break
    else:
        # An empty translation is retried like invalid JSON; the code says which of the two the last reply was.
        if empty:
            return run(fallback.error_result(
                direction, f"The model returned an empty translation {MAX_ATTEMPTS} times; try again or rephrase",
                code="empty_translation", **used))
        return run(fallback.error_result(
            direction, f"LLM reply was not valid JSON after {MAX_ATTEMPTS} attempts",
            code="llm_bad_reply", **used))

    # English -> target: affixes are attached to the stem; drop hyphens next to a known affix (output_check).
    # check_ms covers the hyphen join and the output check; a retry's LLM call counts as llm_ms.
    start = time.perf_counter()
    if direction == "en_to_target":
        parsed["translation"] = join_affix_hyphens(parsed["translation"], grammar_rules, words)
    # English -> target RAG: check the words of the translation against what was retrieved (output_check).
    check = None
    if direction == "en_to_target" and mode == "rag" and lookups is not None:
        check = check_output(parsed["translation"], words, grammar_rules, lookups)
        if check and retry_enabled():
            check_ms += (time.perf_counter() - start) * 1000
            start = time.perf_counter()
            try:
                again = llm.generate([*bundle.messages, AIMessage(content=reply.text),
                                      HumanMessage(content=retry_message(check))])
            except LLMError:
                again = None
            llm_ms += (time.perf_counter() - start) * 1000
            start = time.perf_counter()
            if again is not None:
                tokens_in = _add_tokens(tokens_in, again.tokens_in)
                tokens_out = _add_tokens(tokens_out, again.tokens_out)
                second = parse_reply(again.text)
                if second is not None:
                    parsed, reply = second, again
                    parsed["translation"] = join_affix_hyphens(parsed["translation"], grammar_rules, words)
                    check = check_output(parsed["translation"], words, grammar_rules, lookups)
    check_ms += (time.perf_counter() - start) * 1000
    if check is not None:
        used["unverified_words"], used["missing_words"] = check.unverified_words, check.missing_words

    flagged = [w for w in parsed.get("unknown_words") or [] if isinstance(w, str)]
    used["model_flagged"] = [w for w in _merge_unique(flagged) if w.casefold() not in
                             {m.casefold() for m in used["lookup_misses"]}]
    used["unknown_words"] = _merge_unique(used["lookup_misses"], used["model_flagged"])
    if direction == "en_to_target":  # Yopowi -> English misses are often stems the model does translate
        parsed["translation"] = tag_unknown_words(parsed["translation"], used["unknown_words"])
    return run(TranslationResult(translated_text=parsed["translation"], direction=direction, **used))
