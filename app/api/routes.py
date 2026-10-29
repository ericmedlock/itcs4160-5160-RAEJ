"""
JSON API for translation (SCRUM-115). RAG only; no mode or prompt_version.

    POST /api/translate   English -> target language through the pipeline
    GET  /api/languages   languages with their lexeme counts

Status codes for /api/translate:
    200  a translation, or a fallback that isn't an outage or a setup
         problem (e.g. the LLM's reply wasn't valid JSON): see is_fallback
    422  bad body: text empty or over 500 chars, unknown direction,
         target_to_en (SCRUM-112), unknown lang
    503  a server is temporarily unavailable: database, embedding server
         or LLM
    500  misconfiguration: a setting is missing or invalid (named, never
         its value)
No response or log line contains an LLM URL, host or key.
"""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app import db
from app.controller import router as pipeline
from app.llm.client import get_llm_client
from app.models.schemas import TranslationRequest, TranslationResult
from app.services import dictionary_service

router = APIRouter(prefix="/api", tags=["api"])


class TranslateBody(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=500, description="English text to translate")
    direction: Literal["en_to_target", "target_to_en"] = Field(
        description="Only en_to_target this sprint; target_to_en is SCRUM-112")
    lang: str = Field(min_length=1, description="Target lang.code, e.g. yopowi")


class Language(BaseModel):
    code: str
    name: str
    lexeme_count: int


def _invalid(field: str, message: str) -> HTTPException:
    """A 422 in FastAPI's own validation-error shape."""
    return HTTPException(422, detail=[{"loc": ["body", field], "msg": message, "type": "value_error"}])


@router.post("/translate", response_model=TranslationResult)
def translate(body: TranslateBody) -> TranslationResult:
    """Translate English text into `lang` (dictionary + grammar RAG, then the LLM)."""
    if body.direction == "target_to_en":
        raise _invalid("direction", "target_to_en is not available yet (SCRUM-112); use en_to_target")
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

    result = pipeline.route(
        TranslationRequest(source_text=body.text, source_lang="en", target_lang=body.lang), llm=llm)

    if result.fallback_code == "llm_unavailable":
        raise HTTPException(503, f"LLM server unreachable ({llm.provider})")
    if result.fallback_code == "retrieval_unavailable":
        raise HTTPException(503, "Retrieval unavailable: database or embedding server down")
    if result.fallback_code == "config_error":
        raise HTTPException(500, result.fallback_reason)
    return result


@router.get("/languages", response_model=list[Language])
def languages() -> list[Language]:
    """Every language in the database, with its lexeme count."""
    try:
        rows = dictionary_service.get_languages()
    except db.DatabaseUnavailable:
        raise HTTPException(503, "Database unavailable") from None
    return [Language(code=code, name=name, lexeme_count=count) for code, name, count in rows]
