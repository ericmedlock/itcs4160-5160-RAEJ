"""HTTP layer: JSON API (/api/translate), the web form (/ and /translate), and health checks."""

import logging
from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from app.controller.router import NoKnownWordsError
from app.controller.translator import TranslationFormatError
from app.llm.base import LLMUnavailableError
from app.scoring import round_trip_score
from app.state import AppState

log = logging.getLogger("raej")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
api_router = APIRouter(prefix="/api", tags=["api"])
web_router = APIRouter(tags=["web"])
health_router = APIRouter(tags=["health"])


class TranslateIn(BaseModel):
    text: str = Field(description="Text to translate")
    source_lang: str = Field(description="'en' or the target language code, e.g. 'yopowi'")
    target_lang: str = Field(description="'en' or the target language code")
    round_trip: bool = Field(False, description="Also translate the result back")


def get_state(request: Request) -> AppState:
    app = request.app
    if not hasattr(app.state, "raej"):
        app.state.raej = app.state.state_factory()
    return app.state.raej


def _serialize(state: AppState, outcome, score, translation_id) -> dict:
    grammar = state.registry.grammar
    return {
        "direction": outcome.direction,
        "source_text": outcome.source_text,
        "translation": outcome.translation,
        "notes": outcome.notes,
        "back_translation": outcome.back_translation,
        "back_notes": outcome.back_notes,
        "round_trip_score": score,
        "entries": [asdict(e) for e in outcome.entries],
        "rules_used": [{"rule_key": k, "text": grammar.render([grammar.rules[k]])} for k in outcome.rules_used if k in grammar.rules],
        "oov": [asdict(o) for o in outcome.oov],
        "analyses": [asdict(t) for t in outcome.analyses.tokens] if outcome.analyses else [],
        "validity": round(outcome.analyses.validity, 4) if outcome.analyses else None,
        "retrieval_enabled": outcome.retrieval_enabled,
        "latency_ms": outcome.timings.get("total_ms"),
        "timings": outcome.timings,
        "model": outcome.model,
        "prompt_version": outcome.prompt_version,
        "translation_id": translation_id,
    }


def run_translation(state: AppState, text: str, source_lang: str, target_lang: str, round_trip: bool) -> dict:
    outcome = state.engine.translate(text, source_lang, target_lang, round_trip=round_trip)
    score = round_trip_score(outcome.direction, outcome.source_text, outcome.back_translation) if outcome.back_translation is not None else None
    translation_id = None
    if state.log:
        try:
            translation_id = state.log(outcome, score)
        except Exception:  # noqa: BLE001 - analytics must never break a translation
            log.exception("could not write fact_translation row")
    return _serialize(state, outcome, score, translation_id)


def classify_error(exc: Exception, state: AppState) -> tuple[int, dict]:
    if isinstance(exc, NoKnownWordsError):
        return 422, {"error": f"None of these words are in the {state.registry.name} dictionary, so there is nothing to translate.",
                     "oov": [asdict(o) for o in exc.oov]}
    if isinstance(exc, ValueError):
        return 400, {"error": str(exc)}
    if isinstance(exc, LLMUnavailableError):
        return 503, {"error": f"The language model is not available right now. {exc}"}
    if isinstance(exc, TranslationFormatError):
        return 502, {"error": "The language model did not return a usable answer. Please try again."}
    raise exc


def _languages(state: AppState) -> list[tuple[str, str]]:
    return [("en", "English"), (state.registry.code, state.registry.name)]


# ----------------------------------------------------------------- JSON API


@api_router.post("/translate", summary="Translate text between English and the configured language")
def api_translate(body: TranslateIn, request: Request):
    state = get_state(request)
    try:
        return run_translation(state, body.text, body.source_lang, body.target_lang, body.round_trip)
    except (NoKnownWordsError, ValueError, LLMUnavailableError, TranslationFormatError) as exc:
        status, payload = classify_error(exc, state)
        return JSONResponse(payload, status_code=status)


# ----------------------------------------------------------------- web UI


@web_router.get("/", response_class=HTMLResponse, include_in_schema=False)
def index(request: Request):
    state = get_state(request)
    context = {"languages": _languages(state), "form": {"source_text": "", "source_lang": "en", "target_lang": state.registry.code, "round_trip": False}}
    return templates.TemplateResponse(request, "index.html", context)


@web_router.post("/translate", response_class=HTMLResponse, include_in_schema=False)
def translate_form(request: Request, source_text: str = Form(""), source_lang: str = Form("en"),
                   target_lang: str = Form(""), round_trip: str | None = Form(None)):
    state = get_state(request)
    form = {"source_text": source_text, "source_lang": source_lang, "target_lang": target_lang, "round_trip": bool(round_trip)}
    context = {"languages": _languages(state), "form": form}
    try:
        context["result"] = run_translation(state, source_text, source_lang, target_lang, bool(round_trip))
        status = 200
    except (NoKnownWordsError, ValueError, LLMUnavailableError, TranslationFormatError) as exc:
        status, context["error"] = classify_error(exc, state)
    return templates.TemplateResponse(request, "index.html", context, status_code=status)


# ----------------------------------------------------------------- health


@health_router.get("/health", summary="Database, registry, LLM and embeddings, each checked separately")
def health(request: Request):
    state = get_state(request)
    checks = {name: check() for name, check in state.checks.items()}
    ok = all(c.get("ok") for c in checks.values())
    return JSONResponse({"status": "ok" if ok else "degraded", "checks": checks}, status_code=200 if ok else 503)


@health_router.get("/health/live", summary="Liveness only (the process is up)")
def live():
    return {"status": "alive"}
