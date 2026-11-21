"""
Prompt builder for both experiment modes: full-context baseline and RAG.

Each prompt version has one template, used unchanged in both modes. The modes
differ only in the context passed in (render_full_context vs. the given words
and rules), which keeps the baseline vs. RAG comparison fair.

The rendered context and the source text go in as template variable values,
never into the template text: rendered grammar is JSON full of braces, which
ChatPromptTemplate would otherwise read as variables.

PROMPT_GRAMMAR_FORMAT (text | json, default text) picks how grammar rules
are rendered (app.prompting.render), in both modes. It is part of
template_hash, so the two formats never share a dim_prompt row.
"""

import hashlib
import json
import os
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import tiktoken
from langchain_core.messages import BaseMessage
from langchain_core.prompts import ChatPromptTemplate

from app.prompting import render
from app.services import dictionary_service, grammar_service

# SCRUM-160: one block of generic instructions, shared by English -> target full and RAG prompts so the
# SCRUM-127 comparison differs only in the per-word sections. Word order, adjective and adposition
# position are language facts: they come from the TYPOLOGY rule in the context, in both modes.
_INTRO = (
    "You translate between English and {lang_name}, a constructed language. "
    "Use ONLY the dictionary words and grammar rules provided. Do not invent words. "
)
_SHARED = (
    "Apply the grammar rules exactly (word order, affixes, particles). "
    "Write affixes attached to the stem with no hyphen (a hyphen in a rule only shows where the stem goes). "
    "Write {lang_name} in spelling, never IPA. "
    'Reply with JSON only: {{"translation": "...", "unknown_words": [...], "notes": "..."}}'
)
# No per-word sections (full mode, or RAG without lookups): the plain unknown-word rule.
SYSTEM_TEMPLATE = _INTRO + "If an English word has no entry, write it as [UNK:word]. " + _SHARED

# English -> target RAG with the dictionary grouped by English word (the lookups of this sentence): the
# per-word sections and their unknown-word rule instead. Its template_hash has a marker.
GUIDED_SYSTEM_TEMPLATE = (
    _INTRO
    + "The Dictionary lists the candidate words for each English word: use exactly one candidate per English word. "
    "Words under 'Grammar-handled words' have no dictionary entry on purpose: express them through the grammar rules. "
    "Write [UNK:word] only for the words listed under 'No dictionary entry'; "
    "every other content word has an entry and must be translated with it. "
    + _SHARED
)

# target_to_en (SCRUM-130, preliminary): words are matched by whole
# spelling, so the model must find stems of affixed words from the rules.
REVERSE_SYSTEM_TEMPLATE = (
    "You translate from {lang_name}, a constructed language, into English. "
    "Use ONLY the dictionary words and grammar rules provided. "
    "{lang_name} words may carry prefixes, suffixes or particles that are not in the dictionary list: "
    "use the affix and particle rules (spelling and IPA) to find the stem and its meaning. "
    "If a word can't be identified, write it as [UNK:word]. "
    'Reply with JSON only: {{"translation": "...", "unknown_words": [...], "notes": "..."}}'
)
REVERSE = "target_to_en"

# Context first and sentence last, so the server can reuse the cached prefix.
# v1 = zero-shot; v2 = few-shot (worked examples just before the sentence).
USER_TEMPLATES = {
    "v1": "{context}\n## Translate ({direction})\n{source_text}",
    "v2": "{context}\n## Examples\n{examples}\n## Translate ({direction})\n{source_text}",
}

FEW_SHOT_PATH = Path(__file__).with_name("few_shot_v2.json")


@dataclass(frozen=True)
class PromptBundle:
    messages: list[BaseMessage]
    prompt_version: str
    token_estimate: int  # o200k tokens over all messages; the served model's tokenizer may differ
    template_hash: str  # sha256 of the template text (incl. v2 examples), for dim_prompt


@cache
def _encoding():
    return tiktoken.get_encoding("o200k_base")


def render_examples() -> str:
    """The v2 worked examples: English sentence, then the JSON answer the model should give."""
    examples = json.loads(FEW_SHOT_PATH.read_text(encoding="utf-8"))["examples"]
    return "\n".join(
        f"English: {ex['en']}\nAnswer: "
        + json.dumps({"translation": ex["yo"], "unknown_words": [], "notes": ""}, ensure_ascii=False)
        for ex in examples
    )


def grammar_format() -> str:
    """PROMPT_GRAMMAR_FORMAT: "text" (default) or "json". Raises ValueError for anything else."""
    fmt = os.environ.get("PROMPT_GRAMMAR_FORMAT") or "text"
    if fmt not in render.GRAMMAR_FORMATS:
        raise ValueError("PROMPT_GRAMMAR_FORMAT must be text or json")
    return fmt


def template_hash(prompt_version: str, fmt: str | None = None, direction: str = "en_to_target",
                  guided: bool = False) -> str:
    """sha256 of everything fixed in a prompt version, so a template or example change is a new dim_prompt row.

    `fmt` defaults to grammar_format(). The json hash is the same as before
    SCRUM-129, so earlier JSON runs share its dim_prompt rows; text adds a marker.
    en_to_target hashes are unchanged by SCRUM-130; target_to_en hashes its
    own system template plus a direction marker.
    """
    system = REVERSE_SYSTEM_TEMPLATE if direction == REVERSE else GUIDED_SYSTEM_TEMPLATE if guided else SYSTEM_TEMPLATE
    text = system + "\n" + USER_TEMPLATES[prompt_version]
    if prompt_version == "v2":
        text += "\n" + render_examples()
    if (fmt or grammar_format()) != "json":
        text += f"\ngrammar_format={fmt or grammar_format()}"
    if direction == REVERSE:
        text += f"\ndirection={direction}"
    if guided:
        text += "\nguided_dictionary=1"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_prompt(
    source_text: str,
    direction: str,
    mode: str,
    lang: str,
    words=None,
    rules=None,
    prompt_version: str = "v1",
    lookups=None,
    analyses=None,
) -> PromptBundle:
    """Build the chat messages for one sentence.

    Args:
        source_text: the sentence to translate.
        direction: "en_to_target", or "target_to_en" (reverse system template).
        mode: "full" (whole grammar and dictionary of `lang`) or "rag"
            (only `words` and `rules`; the ORTHOGRAPHY rule's spelling
            table is fetched if `rules` doesn't include it).
        lang: lang.code, e.g. "yopowi".
        words: rag mode: objects with spelling, pos_code, raw_english
            (see dictionary_service.get_lexemes_by_ids). Ignored in full mode.
        rules: rag mode: GrammarRule objects. Ignored in full mode.
        prompt_version: "v1" (zero-shot) or "v2" (few-shot).
        lookups: rag mode, en_to_target: the WordLookup rows of the sentence. Given (even
            empty), the dictionary is grouped by English word with the guided instructions
            (render.render_guided_context); None keeps the plain dictionary.
        analyses: rag mode, target_to_en: word analysis lines (router.analysis_line), added after
            the dictionary as `## Word analysis`; none given, no section.

    Raises:
        ValueError: unknown mode, prompt version, lang or PROMPT_GRAMMAR_FORMAT.
    """
    if prompt_version not in USER_TEMPLATES:
        raise ValueError(f"Unknown prompt_version: {prompt_version!r}")
    guided = mode == "rag" and lookups is not None and direction != REVERSE
    fmt = grammar_format()
    if mode == "full":
        context = render.render_full_context(lang, fmt)
    elif mode == "rag":
        rules = rules or []
        # The spelling of each IPA form comes from the ORTHOGRAPHY rule;
        # fetch it if the caller didn't include it.
        table = None
        if not any(rule.kind == "orthography" for rule in rules):
            found = grammar_service.get_rules_by_kind("orthography", lang)
            table = found[0].doc.get("ipa_to_spelling") if found else None
        if guided:
            context = render.render_guided_context(rules, words or [], lookups, spelling_table=table, fmt=fmt)
        else:
            context = render.render_context(rules, words or [], spelling_table=table, fmt=fmt)
        if direction == REVERSE and analyses:
            context += ("\n## Word analysis (affixed words: prefix [rule] + dictionary stem + suffix [rule])\n"
                        + "\n".join(analyses))
    else:
        raise ValueError(f"Unknown mode: {mode!r} (expected 'full' or 'rag')")

    values = {
        "lang_name": dictionary_service.get_lang_name(lang),
        "context": context,
        "direction": direction,
        "source_text": source_text,
    }
    if prompt_version == "v2":
        values["examples"] = render_examples()

    template = ChatPromptTemplate.from_messages(
        [("system", REVERSE_SYSTEM_TEMPLATE if direction == REVERSE
                    else GUIDED_SYSTEM_TEMPLATE if guided else SYSTEM_TEMPLATE),
         ("human", USER_TEMPLATES[prompt_version])]
    )
    messages = template.format_messages(**values)
    return PromptBundle(
        messages=messages,
        prompt_version=prompt_version,
        token_estimate=sum(len(_encoding().encode(m.content)) for m in messages),
        template_hash=template_hash(prompt_version, fmt, direction, guided),
    )
