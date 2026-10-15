"""
UI-facing endpoints.

Collects source text, source language, and target language from the user
and hands them to the direction router (app.controller.router), which
dispatches to the appropriate parser. No language auto-detection: the
user explicitly selects both source and target language and direction
in the form.
"""

from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parent / "templates")


@router.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    """Render the translation form."""
    return templates.TemplateResponse(request, "index.html")


@router.post("/translate", response_class=HTMLResponse)
def translate(
    request: Request,
    source_text: str = Form(...),
    source_lang: str = Form(...),
    target_lang: str = Form(...),
) -> HTMLResponse:
    """Submit a translation request to the controller and render the result.

    TODO: build a TranslationRequest (app.models.schemas), pass it to
    app.controller.router.route(), and render the TranslationResult.
    """
    raise NotImplementedError
