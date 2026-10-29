"""
FastAPI application entrypoint.

Wires together the web layer (app.web), the runtime translation pipeline
(app.controller), and backing services (app.services) into a single ASGI
app. Run locally with `uvicorn app.main:app --reload`, or via
`docker compose up` using the Dockerfile in this directory.
"""

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse

from app import db
from app.api.routes import router as api_router
from app.llm.client import get_llm_client
from app.web.routes import router as web_router

app = FastAPI(title="RAEJ")
app.include_router(web_router)
app.include_router(api_router)


@app.exception_handler(db.DatabaseUnavailable)
def database_unavailable(_request, exc: db.DatabaseUnavailable) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "status": "error",
            "message": f"Backend could NOT run '{db.VERSION_QUERY}' against PostgreSQL.",
            "query": db.VERSION_QUERY,
            "detail": str(exc),
        },
    )


def postgres_ok() -> bool:
    """True if Postgres answers `SELECT 1`."""
    try:
        db.fetch_all("SELECT 1")
        return True
    except db.DatabaseUnavailable:
        return False


@app.get("/health")
def health() -> dict:
    """Status of each dependency and which LLM provider is active.

    Always HTTP 200 (setup.sh waits on it, and the app is alive even when
    a dependency is down); "degraded" if Postgres or the LLM is unreachable
    or the LLM settings are incomplete (then llm_provider and model are null).
    """
    try:
        llm = get_llm_client()
    except ValueError:
        llm = None
    postgres = postgres_ok()
    llm_up = llm is not None and llm.is_reachable()
    return {
        "status": "ok" if postgres and llm_up else "degraded",
        "postgres": postgres,
        "llm": llm_up,
        "llm_provider": llm.provider if llm else None,
        "model": llm.model if llm else None,
    }


@app.get("/health/db")
def health_db(version: str = Depends(db.current_postgres_version)) -> dict:
    """Readiness check: runs a query against Postgres and returns its result."""
    return {
        "status": "ok",
        "message": f"Backend ran '{db.VERSION_QUERY}' against PostgreSQL and got a result.",
        "query": db.VERSION_QUERY,
        "result": version,
    }
