"""Everything the web app needs, built once at startup: lexicon registry, engine, health checks, request logger.

Grammar is not loaded here: the engine reads it from Postgres per request (app.grammar.SqlGrammarSource).
"""

import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx
import psycopg2

from app.analytics import log_translation
from app.controller.router import TranslationEngine, TranslationOutcome
from app.controller.translator import TEMPLATE_HASH
from app.grammar import SqlGrammarSource
from app.llm.client import get_llm_client
from app.llm.embeddings import get_embedder, lmstudio_api_key
from app.registry import LanguageRegistry
from app.services.vector_service import PgVectorSearcher
from db.connection import connect

log = logging.getLogger("raej")


@dataclass
class AppState:
    registry: LanguageRegistry
    engine: TranslationEngine
    checks: dict[str, Callable[[], dict]]
    log: Callable[[TranslationOutcome, float | None], int | None] | None = None


def make_logger(registry: LanguageRegistry, llm, connect_fn) -> Callable[[TranslationOutcome, float | None], int]:
    def write(outcome: TranslationOutcome, round_trip_score: float | None) -> int:
        conn = connect_fn()
        try:
            return log_translation(
                conn, lang_id=registry.lang_id, provider=getattr(llm, "provider", "lmstudio"), model=llm.model,
                prompt_version=outcome.prompt_version, template_hash=TEMPLATE_HASH, direction=outcome.direction,
                retrieval_enabled=outcome.retrieval_enabled, source_text=outcome.source_text, output_text=outcome.translation,
                latency_ms=outcome.timings.get("total_ms"), tokens_in=outcome.tokens_in or None, tokens_out=outcome.tokens_out or None,
                oov_count=len(outcome.oov), e3_roundtrip=round_trip_score,
            )
        finally:
            conn.close()

    return write


def _check(fn) -> Callable[[], dict]:
    def run() -> dict:
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - a health check reports, it never raises
            return {"ok": False, "detail": f"{type(exc).__name__}: {exc}"}

    return run


def database_check() -> dict:
    conn = connect(connect_timeout=3)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        return {"ok": True}
    finally:
        conn.close()


def llm_check(llm) -> Callable[[], dict]:
    def run() -> dict:
        if getattr(llm, "provider", "") != "lmstudio":
            return {"ok": bool(os.environ.get("OPENAI_API_KEY")), "model": llm.model, "detail": "OPENAI_API_KEY set" if os.environ.get("OPENAI_API_KEY") else "OPENAI_API_KEY missing"}
        headers = {"Authorization": f"Bearer {lmstudio_api_key()}"}
        response = httpx.get(f"{llm.base_url.rstrip('/')}/models", headers=headers, timeout=3)
        models = [m["id"] for m in response.json().get("data", [])] if response.status_code == 200 else []
        ok = response.status_code == 200 and llm.model in models
        detail = "reachable" if ok else f"HTTP {response.status_code}; {llm.model!r} not listed" if response.status_code == 200 else f"HTTP {response.status_code}"
        return {"ok": ok, "model": llm.model, "url": llm.base_url, "detail": detail}

    return run


def _connect_with_retry(attempts: int = 15, delay: float = 2.0):
    for attempt in range(1, attempts + 1):
        try:
            return connect()
        except psycopg2.OperationalError:
            if attempt == attempts:
                raise
            time.sleep(delay)


def build_state() -> AppState:
    code = os.environ.get("RAEJ_LANG_CODE", "yopowi")
    conn = _connect_with_retry()
    try:
        registry = LanguageRegistry.load(conn, code)  # raises RegistryError -> the app refuses to start
    finally:
        conn.close()
    llm = get_llm_client()
    embedder = get_embedder()
    vector = PgVectorSearcher(connect, embedder, registry.lang_id)
    embedded = vector.count()
    if not embedded:
        log.warning("no %s embeddings for %s: semantic fallback disabled (run the ingest pipeline)", embedder.model, code)
    engine = TranslationEngine(registry, llm, vector if embedded else None, grammar=SqlGrammarSource(connect, code))
    checks = {
        "database": _check(database_check),
        "registry": _check(lambda: {"ok": True, "lang": registry.code, "counts": registry.counts}),
        "llm": _check(llm_check(llm)),
        "embeddings": _check(lambda: {"ok": (n := vector.count()) > 0, "model": embedder.model, "count": n}),
    }
    log.info("RAEJ ready: %s %s, %d embeddings, LLM %s", code, registry.counts, embedded, llm.model)
    return AppState(registry, engine, checks, make_logger(registry, llm, connect))
