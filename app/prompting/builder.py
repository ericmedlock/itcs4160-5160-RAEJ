"""
Prompt builder for both experiment modes: full-context baseline and RAG.

Each prompt version has one template, used unchanged in both modes. The modes
differ only in the context passed in (render_full_context vs. the given words
and rules), which keeps the baseline vs. RAG comparison fair.

The rendered context and the source text go in as template variable values,
never into the template text: rendered grammar is JSON full of braces, which
ChatPromptTemplate would otherwise read as variables.
"""

import hashlib
import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import tiktoken
from langchain_core.messages import BaseMessage
from langchain_core.prompts import ChatPromptTemplate

from app.prompting import render
from app.services import dictionary_service, grammar_service

SYSTEM_TEMPLATE = (
    "You translate between English and {lang_name}, a constructed language. "
    "Use ONLY the dictionary words and grammar rules provided. Do not invent words. "
    "If an English word has no entry, write it as [UNK:word]. "
    "Apply the grammar rules exactly (word order, affixes, particles). "
    "Write {lang_name} in spelling, never IPA. "
    'Reply with JSON only: {{"translation": "...", "unknown_words": [...], "notes": "..."}}'
)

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


def template_hash(prompt_version: str) -> str:
    """sha256 of everything fixed in a prompt version, so a template or example change is a new dim_prompt row."""
    text = SYSTEM_TEMPLATE + "\n" + USER_TEMPLATES[prompt_version]
    if prompt_version == "v2":
        text += "\n" + render_examples()
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_prompt(
    source_text: str,
    direction: str,
    mode: str,
    lang: str,
    words=None,
    rules=None,
    prompt_version: str = "v1",
) -> PromptBundle:
    """Build the chat messages for one sentence.

    Args:
        source_text: the sentence to translate.
        direction: translation direction flag, e.g. "en_to_target".
        mode: "full" (whole grammar and dictionary of `lang`) or "rag"
            (only `words` and `rules`; the ORTHOGRAPHY rule's spelling
            table is fetched if `rules` doesn't include it).
        lang: lang.code, e.g. "yopowi".
        words: rag mode: objects with spelling, pos_code, raw_english
            (see dictionary_service.get_lexemes_by_ids). Ignored in full mode.
        rules: rag mode: GrammarRule objects. Ignored in full mode.
        prompt_version: "v1" (zero-shot) or "v2" (few-shot).

    Raises:
        ValueError: unknown mode, prompt version or lang.
    """
    if prompt_version not in USER_TEMPLATES:
        raise ValueError(f"Unknown prompt_version: {prompt_version!r}")
    if mode == "full":
        context = render.render_full_context(lang)
    elif mode == "rag":
        rules = rules or []
        # The spelling of each IPA form comes from the ORTHOGRAPHY rule;
        # fetch it if the caller didn't include it.
        table = None
        if not any(rule.kind == "orthography" for rule in rules):
            found = grammar_service.get_rules_by_kind("orthography", lang)
            table = found[0].doc.get("ipa_to_spelling") if found else None
        context = render.render_context(rules, words or [], spelling_table=table)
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
        [("system", SYSTEM_TEMPLATE), ("human", USER_TEMPLATES[prompt_version])]
    )
    messages = template.format_messages(**values)
    return PromptBundle(
        messages=messages,
        prompt_version=prompt_version,
        token_estimate=sum(len(_encoding().encode(m.content)) for m in messages),
        template_hash=template_hash(prompt_version),
    )
