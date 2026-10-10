"""Main translator: a LangChain ChatPromptTemplate + the LLM, answering in JSON.

System message = translation rules + the selected grammar rules.
User message   = source text + dictionary entries / word analyses + OOV list.
The reply must be {"translation": "...", "notes": "..."}; on a bad reply we ask once for a repair.
"""

import hashlib
import json
import re
from dataclasses import dataclass, field

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.prompts import ChatPromptTemplate

from app.controller.fallback import OOVWord
from app.controller.retrieval import RetrievedEntry, format_entry
from app.llm.reasoning import extract_final_answer

PROMPT_VERSION = "v1"

SYSTEM_TO_TARGET = """You translate English into {lang_name}, a constructed language. You know {lang_name} ONLY from the dictionary entries and grammar rules given here.

How to translate:
1. Use only {lang_name} words from the dictionary entries, spelled exactly as given. Never invent words.
2. If an English word has several candidates, use the first one unless the sentence clearly needs another.
3. Apply the grammar rules: follow the word order, attach prefixes and suffixes directly to the word with no hyphen or space (pick the form whose condition fits the stem), and write particles as separate words.
4. Write {lang_name} spelling, never IPA (forms are shown as "spelling /IPA/").
5. If a word is listed as unknown, keep the English word in [square brackets].
6. Translate the meaning only; do not add words that are not in the source.

Grammar rules:
{grammar}

Reply with ONLY one JSON object and no other text: {{"translation": "<the {lang_name} sentence>", "notes": "<one short sentence about your choices>"}}"""

HUMAN_TO_TARGET = """Translate this English text into {lang_name}.

English: {source_text}

Dictionary entries (English word: {lang_name} candidates, best first):
{entries}

Unknown words (no dictionary entry): {oov}"""

SYSTEM_TO_ENGLISH = """You translate {lang_name}, a constructed language, into English. You know {lang_name} ONLY from the word analyses and grammar rules given here.

How to translate:
1. Each {lang_name} word comes with its possible analyses (a dictionary word, or a stem plus affixes). Pick the reading that makes the sentence make sense.
2. Words marked AMBIGUOUS can be read more than one way (for example an affix that is also a word). Decide from context.
3. Use the grammar rules to recover tense, person, plural, questions and word order.
4. Write natural English. Keep unknown words as they are.

Grammar rules:
{grammar}

Reply with ONLY one JSON object and no other text: {{"translation": "<the English sentence>", "notes": "<one short sentence about your choices>"}}"""

HUMAN_TO_ENGLISH = """Translate this {lang_name} text into English.

{lang_name}: {source_text}

Word analyses:
{analyses}"""

REPAIR = ('Your previous reply was not valid JSON in the required shape. Reply again with ONLY this JSON object and nothing else: '
          '{"translation": "...", "notes": "..."}')

PROMPTS = {
    "en_to_target": ChatPromptTemplate.from_messages([("system", SYSTEM_TO_TARGET), ("human", HUMAN_TO_TARGET)]),
    "target_to_en": ChatPromptTemplate.from_messages([("system", SYSTEM_TO_ENGLISH), ("human", HUMAN_TO_ENGLISH)]),
}
TEMPLATE_HASH = hashlib.sha1("\n".join([SYSTEM_TO_TARGET, HUMAN_TO_TARGET, SYSTEM_TO_ENGLISH, HUMAN_TO_ENGLISH, REPAIR]).encode()).hexdigest()


class TranslationFormatError(RuntimeError):
    """The model did not return the required JSON, even after one repair request."""


@dataclass
class LLMTranslation:
    translation: str
    notes: str
    attempts: int
    raw: list[str] = field(default_factory=list)


def build_messages(direction: str, source_text: str, lang_name: str, grammar_text: str,
                   entries: list[RetrievedEntry] | None = None, oov: list[OOVWord] | None = None,
                   analyses_text: str | None = None, retrieval_enabled: bool = True) -> list[BaseMessage]:
    if direction == "en_to_target":
        if retrieval_enabled:
            entries_text = "\n".join(format_entry(e) for e in entries or []) or "(none found)"
        else:
            entries_text = "(not provided for this run: rely on the grammar rules only)"
        oov_text = ", ".join(f"{o.term} ({o.reason})" for o in oov or []) or "none"
        return PROMPTS[direction].format_messages(lang_name=lang_name, grammar=grammar_text or "(none)",
                                                  source_text=source_text, entries=entries_text, oov=oov_text)
    if direction == "target_to_en":
        return PROMPTS[direction].format_messages(lang_name=lang_name, grammar=grammar_text or "(none)",
                                                  source_text=source_text, analyses=analyses_text or "(none)")
    raise ValueError(f"unknown direction {direction!r}")


def parse_response(text: str) -> dict:
    text = extract_final_answer(text)
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    candidates = []
    try:
        candidates.append(json.loads(text))
    except json.JSONDecodeError:
        decoder = json.JSONDecoder()
        for match in re.finditer(r"\{", text):
            try:
                candidates.append(decoder.raw_decode(text[match.start():])[0])
                break
            except json.JSONDecodeError:
                continue
    for value in candidates:
        if isinstance(value, dict) and isinstance(value.get("translation"), str):
            notes = value.get("notes", "")
            return {"translation": value["translation"].strip(), "notes": notes if isinstance(notes, str) else json.dumps(notes)}
    raise ValueError(f"not a translation JSON object: {text[:200]!r}")


def translate(llm, messages: list[BaseMessage]) -> LLMTranslation:
    first = llm.generate(messages)
    try:
        parsed = parse_response(first)
        return LLMTranslation(parsed["translation"], parsed["notes"], 1, [first])
    except ValueError:
        pass
    second = llm.generate(messages + [AIMessage(first), HumanMessage(REPAIR)])
    try:
        parsed = parse_response(second)
    except ValueError as exc:
        raise TranslationFormatError(f"the model did not return valid JSON after one repair attempt: {second[:200]!r}") from exc
    return LLMTranslation(parsed["translation"], parsed["notes"], 2, [first, second])
