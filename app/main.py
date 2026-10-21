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
from app.web.routes import router as web_router

app = FastAPI(title="RAEJ")
app.include_router(web_router)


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


@app.get("/health")
def health() -> dict:
    """Basic liveness check; does not touch Postgres or the LLM."""
    return {"status": "ok"}


@app.get("/health/db")
def health_db(version: str = Depends(db.current_postgres_version)) -> dict:
    """Readiness check: runs a query against Postgres and returns its result."""
    return {
        "status": "ok",
        "message": f"Backend ran '{db.VERSION_QUERY}' against PostgreSQL and got a result.",
        "query": db.VERSION_QUERY,
        "result": version,
    }
