"""Tests for the FastAPI entrypoint: home page, liveness, and the Postgres check."""

from fastapi.testclient import TestClient

from app import db
from app.main import app

client = TestClient(app)


def test_health_returns_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_home_page_renders() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "RAEJ Translator" in response.text


def test_health_db_reports_postgres_version() -> None:
    app.dependency_overrides[db.current_postgres_version] = lambda: "PostgreSQL 16.4"
    try:
        response = client.get("/health/db")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "postgres": "PostgreSQL 16.4"}


def test_health_db_returns_503_when_postgres_is_down() -> None:
    def down() -> str:
        raise db.DatabaseUnavailable("connection refused")

    app.dependency_overrides[db.current_postgres_version] = down
    try:
        response = client.get("/health/db")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503
    assert response.json() == {"status": "error", "detail": "connection refused"}


def test_postgres_version_runs_a_query() -> None:
    executed = []

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, query):
            executed.append(query)

        def fetchone(self):
            return ("PostgreSQL 16.4 on aarch64",)

    class Conn:
        def cursor(self):
            return Cursor()

        def close(self):
            pass

    assert db.postgres_version(connect=Conn) == "PostgreSQL 16.4 on aarch64"
    assert executed == ["SELECT version()"]
