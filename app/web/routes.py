"""
UI-facing endpoints.

For now the page is a single-word demo: the user picks an English word and
the backend looks it up in the Yopowi dictionary with one SQL query
(app.services.dictionary_service). No LLM is involved. The full pipeline
(app.controller.router) will replace this once it exists.
"""

from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app import db
from app.services import dictionary_service

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parent / "templates")

DEMO_LANG = "yopowi"
# Common English words that have an exact gloss match in the Yopowi dictionary.
DEMO_WORDS = (
    "water", "fire", "eat", "drink", "house", "dog", "sun", "moon",
    "bread", "man", "woman", "tree", "bird", "eye", "mother",
)


@router.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    """Render the word-lookup form."""
    return templates.TemplateResponse(request, "index.html", {"words": DEMO_WORDS})


@router.post("/translate", response_class=HTMLResponse)
def translate(request: Request, word: str = Form(...)) -> HTMLResponse:
    """Look up one English word in the Yopowi dictionary (SQL only) and render the matches."""
    context = {
        "words": DEMO_WORDS,
        "word": word,
        "lang": DEMO_LANG,
        "query": dictionary_service.SEARCH_SQL,
    }
    try:
        context["entries"] = dictionary_service.search_by_word(word, DEMO_LANG)
    except db.DatabaseUnavailable as exc:
        context["error"] = str(exc)
    return templates.TemplateResponse(request, "index.html", context)
