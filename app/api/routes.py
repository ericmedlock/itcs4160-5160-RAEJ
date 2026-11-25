"""
JSON API for translation (SCRUM-115). RAG by default; optional mode "full"
(SCRUM-127, the full-context baseline). No prompt_version (always v1).

    POST /api/translate   English -> target language (en_to_target), or
                          target language -> English (target_to_en,
                          preliminary: whole-word lookup, SCRUM-130)
    GET  /api/languages   languages with their lexeme counts
    POST /api/detect-language  is the text English or the target language?
                          (word-language classifier from the Spark
                          pipeline's model layer, SCRUM-134 experiment)
    GET  /api/gold-sentences  the gold-set sentences [{id, en, yo}], file
                          order; [] when data/gold_set.json is missing

Status codes for /api/translate:
    200  a translation, or a fallback that isn't an outage or a setup
         problem (e.g. the LLM's reply wasn't valid JSON): see is_fallback
    Any 200 result may carry `warnings` (text looks like the other language
    than `direction`; the translation is still done).
    422  bad body: text empty or over 500 chars, unknown direction,
         unknown lang
    503  a server is temporarily unavailable: database, embedding server
         or LLM
    500  misconfiguration: a setting is missing or invalid (named, never
         its value), or the LLM refused the request (llm_rejected, e.g. the
         prompt is longer than the model's loaded context window)
No response or log line contains an LLM URL, host or key.
"""

import logging
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app import db
from app.controller import router as pipeline
from app.llm.client import get_llm_client
from app.models.schemas import TranslationRequest, TranslationResult
from app.services import dictionary_service, gold_reference, language_detect, results_service

router = APIRouter(prefix="/api", tags=["api"])
logger = logging.getLogger(__name__)


class TranslateBody(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=500, description="Text to translate, in the source language")
    direction: Literal["en_to_target", "target_to_en"] = Field(
        description="en_to_target: English -> lang. target_to_en: lang -> English "
                    "(preliminary: words matched by whole spelling; the model works out affixes)")
    lang: str = Field(min_length=1, description="The non-English lang.code, e.g. yopowi")
    mode: Literal["rag", "full"] = Field(
        "rag", description="rag: only the retrieved words and selected rules in the prompt (default). "
                           "full: the whole dictionary and grammar (SCRUM-127 baseline; needs a model "
                           "loaded with at least 40,960 tokens of context)")


class DetectBody(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=500, description="Text to classify")
    lang: str = Field(pattern="^[a-z0-9_]+$", description="The non-English lang.code, e.g. yopowi")


class Language(BaseModel):
    code: str
    name: str
    lexeme_count: int


def direction_warnings(text: str, lang: str, direction: str) -> list[str]:
    """A warning when the word-language classifier says the text is the other language than `direction` expects.

    No classifier for `lang` (its weights file is missing): no warning.
    """
    try:
        found = language_detect.detect(text, lang)
    except FileNotFoundError:
        return []
    if found["language"] is None:
        return []
    says_english = found["language"] == "english"
    if says_english == (direction == "en_to_target"):
        return []
    expected, looks = ("English", lang.capitalize()) if direction == "en_to_target" else (lang.capitalize(), "English")
    return [f"The direction expects {expected} text, but the text looks like {looks} "
            f"(average P(English) {found['p_english']:.2f}). Check the direction."]


def _invalid(field: str, message: str) -> HTTPException:
    """A 422 in FastAPI's own validation-error shape."""
    return HTTPException(422, detail=[{"loc": ["body", field], "msg": message, "type": "value_error"}])


@router.post("/translate", response_model=TranslationResult)
def translate(body: TranslateBody) -> TranslationResult:
    """Translate between English and `lang` in `direction` (dictionary + grammar RAG, then the LLM)."""
    try:
        dictionary_service.get_lang_name(body.lang)
    except ValueError:
        raise _invalid("lang", f"Unknown language: {body.lang!r}") from None
    except db.DatabaseUnavailable:
        raise HTTPException(503, "Database unavailable") from None
    try:
        llm = get_llm_client()
    except ValueError as exc:
        raise HTTPException(500, f"Configuration error: {exc}") from None

    if body.direction == "target_to_en":
        request = TranslationRequest(source_text=body.text, source_lang=body.lang, target_lang="en")
    else:
        request = TranslationRequest(source_text=body.text, source_lang="en", target_lang=body.lang)
    result = pipeline.route(request, mode=body.mode, llm=llm)

    if result.fallback_code == "llm_unavailable":
        raise HTTPException(503, f"LLM server unreachable ({llm.provider})")
    if result.fallback_code == "llm_rejected":
        raise HTTPException(500, f"LLM rejected the request ({llm.provider}): the prompt may be longer than "
                                 "the model's loaded context window")
    if result.fallback_code == "retrieval_unavailable":
        raise HTTPException(503, "Retrieval unavailable: database or embedding server down")
    if result.fallback_code == "config_error":
        raise HTTPException(500, result.fallback_reason)
    return result.model_copy(update={"warnings": direction_warnings(body.text, body.lang, body.direction)})


@router.get("/languages", response_model=list[Language])
def languages() -> list[Language]:
    """Every language in the database, with its lexeme count."""
    try:
        rows = dictionary_service.get_languages()
    except db.DatabaseUnavailable:
        raise HTTPException(503, "Database unavailable") from None
    return [Language(code=code, name=name, lexeme_count=count) for code, name, count in rows]


@router.post("/detect-language")
def detect_language(body: DetectBody) -> dict:
    """Label each a-z word English or `lang` and the text by the average P(english)."""
    try:
        return language_detect.detect(body.text, body.lang)
    except FileNotFoundError as exc:
        logger.warning("detect-language: %s", exc)  # the file path stays in the server log
        raise HTTPException(503, f"Language detection is not available for {body.lang!r}") from None


@router.get("/gold-sentences")
def gold_sentences() -> list[dict]:
    """The gold-set sentences for the page's "Try a gold sentence" list; [] if the file is missing."""
    return gold_reference.list_sentences()


@router.get("/results")
def results() -> dict:
    """The Results page's data: evaluation results read from committed files (never the LLM).

    Cards in order: headline, prompting, rule_selection, parallel, timing, testing, explorer, models.
    Each has its source files and dates; a card whose file is missing has "available": false and a reason.
    """
    return results_service.get_results()
