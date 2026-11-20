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
import time
from dataclasses import dataclass

from app.controller import fallback
from app.llm.base import LLMClient, LLMError
from app.llm.client import get_llm_client
from app.models.schemas import GrammarRule, Lexeme, RuleGiven, TranslationResult, WordUsed
from app.prompting.builder import build_prompt
from app.prompting.render import render_rule_text

# One retry on a reply that isn't the JSON the prompt asks for.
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


def parse_reply(text: str) -> dict | None:
    """The reply as a dict with a string "translation", or None if it isn't valid.

    Tolerates a ```json fence and text around the JSON object.
    """
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        return None
    try:
        reply = json.loads(text[start:end + 1])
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
        llm: chat client; defaults to get_llm_client().

    Returns:
        The run; its result is a fallback (is_fallback=True, empty
        translation) if the LLM can't be reached or its reply is not
        valid JSON after one retry.
    """
    llm = llm or get_llm_client()
    start = time.perf_counter()
    bundle = build_prompt(source_text, direction, mode, lang,
                          words=words, rules=grammar_rules, prompt_version=prompt_version)
    prompt_ms = (time.perf_counter() - start) * 1000
    llm_ms = 0.0
    if mode == "full":
        words = []  # the whole dictionary is in the prompt; not listed word by word
    used = {
        "words_used": [w.spelling for w in words],
        "words": [WordUsed(spelling=w.spelling, gloss=w.raw_english) for w in words],
        "rules_used": [r.rule_key for r in grammar_rules],
        "rules": rules_given(grammar_rules),
        "unknown_words": list(unknown_words),
        "mode": mode,
    }
    model, tokens_in, tokens_out = llm.model, None, None

    def run(result: TranslationResult) -> TranslationRun:
        return TranslationRun(result, prompt_version, bundle.template_hash,
                              llm.provider, model, tokens_in, tokens_out, prompt_ms, llm_ms)

    for _ in range(MAX_ATTEMPTS):
        start = time.perf_counter()
        try:
            reply = llm.generate(bundle.messages)
        except LLMError as exc:
            llm_ms += (time.perf_counter() - start) * 1000
            return run(fallback.error_result(direction, f"LLM unavailable: {exc}", code="llm_unavailable", **used))
        llm_ms += (time.perf_counter() - start) * 1000
        model = reply.model
        tokens_in = _add_tokens(tokens_in, reply.tokens_in)
        tokens_out = _add_tokens(tokens_out, reply.tokens_out)
        parsed = parse_reply(reply.text)
        if parsed is not None:
            break
    else:
        return run(fallback.error_result(
            direction, f"LLM reply was not valid JSON after {MAX_ATTEMPTS} attempts",
            code="llm_bad_reply", **used))

    flagged = [w for w in parsed.get("unknown_words") or [] if isinstance(w, str)]
    used["unknown_words"] += [w for w in flagged if w not in used["unknown_words"]]
    return run(TranslationResult(translated_text=parsed["translation"], direction=direction, **used))
