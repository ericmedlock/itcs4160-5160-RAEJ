"""FastAPI entrypoint. Run with `uvicorn app.main:app` (the compose `app` service does this).

At startup the LanguageRegistry is loaded from Postgres; the app refuses to start on an empty or stale database.
"""

import logging
from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.state import AppState, build_state
from app.web.routes import api_router, health_router, web_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def create_app(state_factory: Callable[[], AppState] | None = None) -> FastAPI:
    factory = state_factory or build_state

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not hasattr(app.state, "raej"):
            app.state.raej = factory()
        yield

    app = FastAPI(
        title="RAEJ",
        description="Retrieval-augmented translation between English and a constructed language (dictionary + grammar, no parallel corpus).",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.state_factory = factory
    app.include_router(api_router)
    app.include_router(web_router)
    app.include_router(health_router)
    return app


app = create_app()
