"""Tests for the FastAPI entrypoint: home page, liveness, and the Postgres check."""

from fastapi.testclient import TestClient

from app import db
from app.main import app

client = TestClient(app)


def test_health_returns_ok(monkeypatch) -> None:
    import app.main as main

    class ReachableLLM:
        provider, model = "lmstudio", "some-model"

        def is_reachable(self):
            return True

    monkeypatch.setattr(main, "postgres_ok", lambda: True)
    monkeypatch.setattr(main, "get_llm_client", ReachableLLM)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "postgres": True, "llm": True,
                               "llm_provider": "lmstudio", "model": "some-model"}


def test_home_page_renders() -> None:
    response = client.get("/lookup")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "RAEJ Translator" in response.text
    assert '<select id="word" name="word">' in response.text
    assert '<option value="water"' in response.text
    assert "source_lang" not in response.text and "target_lang" not in response.text


def test_translate_shows_dictionary_matches(monkeypatch) -> None:
    from app.models.schemas import DictionaryEntry
    from app.services import dictionary_service

    entry = DictionaryEntry(lexeme_id=1, sense_id=2, lang="yopowi", spelling="ketya",
                            ipa="ketja", pos_code="n", gloss_norm="fire")
    monkeypatch.setattr(dictionary_service, "search_by_word", lambda word, lang: [entry])
    response = client.post("/translate", data={"word": "fire"})
    assert response.status_code == 200
    assert "<strong>ketya</strong> /ketja/ (n)" in response.text
    assert '<option value="fire" selected>' in response.text
    assert "FROM v_gloss_candidates" in response.text


def test_translate_reports_no_match(monkeypatch) -> None:
    from app.services import dictionary_service

    monkeypatch.setattr(dictionary_service, "search_by_word", lambda word, lang: [])
    response = client.post("/translate", data={"word": "water"})
    assert 'No match for "water"' in response.text


def test_translate_reports_database_error(monkeypatch) -> None:
    from app.services import dictionary_service

    def down(word, lang):
        raise db.DatabaseUnavailable("connection refused")

    monkeypatch.setattr(dictionary_service, "search_by_word", down)
    response = client.post("/translate", data={"word": "water"})
    assert response.status_code == 200
    assert "Could not query PostgreSQL:</strong> connection refused" in response.text


def test_health_db_reports_postgres_version() -> None:
    app.dependency_overrides[db.current_postgres_version] = lambda: "PostgreSQL 16.4"
    try:
        response = client.get("/health/db")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "message": "Backend ran 'SELECT version()' against PostgreSQL and got a result.",
        "query": "SELECT version()",
        "result": "PostgreSQL 16.4",
    }


def test_health_db_returns_503_when_postgres_is_down() -> None:
    def down() -> str:
        raise db.DatabaseUnavailable("connection refused")

    app.dependency_overrides[db.current_postgres_version] = down
    try:
        response = client.get("/health/db")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503
    assert response.json() == {
        "status": "error",
        "message": "Backend could NOT run 'SELECT version()' against PostgreSQL.",
        "query": "SELECT version()",
        "detail": "connection refused",
    }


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
