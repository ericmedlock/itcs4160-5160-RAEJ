"""
FastAPI application entrypoint.

Wires together the web layer (app.web), the runtime translation pipeline
(app.controller), and backing services (app.services) into a single ASGI
app. Run locally with `uvicorn app.main:app --reload`, or via
`docker compose up` using the Dockerfile in this directory.
"""

from fastapi import FastAPI

app = FastAPI(title="RAEJ")

# TODO: include app.web.routes.router once implemented
# from app.web.routes import router as web_router
# app.include_router(web_router)


@app.get("/health")
def health() -> dict:
    """Basic liveness check; does not verify DB/LLM connectivity.

    TODO: extend to optionally check Postgres, MongoDB, and the
    configured LLM backend (see app.llm.client) are reachable.
    """
    return {"status": "ok"}
