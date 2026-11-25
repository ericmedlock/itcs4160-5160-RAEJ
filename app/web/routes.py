"""
UI-facing endpoints.

  GET /         sentence translation page (static/translate.html): plain
                HTML + JS that calls POST /api/translate only.
  GET /static/app.css  the look both pages share (header, colours, type, cards).
  GET /results  the Results page (static/results.html): evaluation results from
                GET /api/results, read from committed files (no LLM).
  GET /lookup   the Sprint 2 single-word demo: pick an English word and
                the backend looks it up in the Yopowi dictionary with one
                SQL query (app.services.dictionary_service), no LLM. Its
                form posts to POST /translate.
"""

from pathlib import Path

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates

from app import db
from app.services import dictionary_service, results_service

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parent / "templates")
SENTENCE_PAGE = Path(__file__).resolve().parent / "static" / "translate.html"
RESULTS_PAGE = Path(__file__).resolve().parent / "static" / "results.html"
STYLESHEET = Path(__file__).resolve().parent / "static" / "app.css"

DEMO_LANG = "yopowi"
# Common English words that have an exact gloss match in the Yopowi dictionary.
DEMO_WORDS = (
    "water", "fire", "eat", "drink", "house", "dog", "sun", "moon",
    "bread", "man", "woman", "tree", "bird", "eye", "mother",
)


@router.get("/", include_in_schema=False)
def sentence_page() -> FileResponse:
    """The sentence translation page (calls POST /api/translate)."""
    return FileResponse(SENTENCE_PAGE, media_type="text/html")


@router.get("/static/app.css", include_in_schema=False)
def stylesheet() -> FileResponse:
    """The stylesheet the Translate and Results pages share."""
    return FileResponse(STYLESHEET, media_type="text/css")


@router.get("/results", response_class=FileResponse)
def results_page() -> FileResponse:
    """The Results page: evaluation results from GET /api/results (committed files; works without the LLM)."""
    return FileResponse(RESULTS_PAGE, media_type="text/html")


@router.get("/results/demo-video", include_in_schema=False)
def demo_video() -> FileResponse:
    """The UI test demo recording (evaluation/results/sprint5/ui_tests/demo_backup.mp4), if it is there."""
    path = results_service.video_path()
    if path is None:
        raise HTTPException(404, "Demo video not available")
    return FileResponse(path, media_type="video/mp4")


@router.get("/lookup", response_class=HTMLResponse)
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
