"""Phase 4: JSON API, web UI, health and request logging (FastAPI TestClient, fake LLM)."""

import json

import pytest
from fastapi.testclient import TestClient

from app.controller.router import TranslationEngine
from app.llm.base import LLMUnavailableError
from app.main import create_app
from app.state import AppState
from tests.fakes import FakeLLM

OK = {"ok": True}


def make_client(registry, grammar_source, responses=None, error=None, checks=None):
    llm = FakeLLM(responses, error=error)
    logged = []
    state = AppState(
        registry=registry,
        engine=TranslationEngine(registry, llm, grammar=grammar_source),
        checks=checks or {"database": lambda: OK, "registry": lambda: OK, "llm": lambda: OK, "embeddings": lambda: OK},
        log=lambda outcome, score: logged.append((outcome, score)) or len(logged),
    )
    return TestClient(create_app(lambda: state)), llm, logged


def reply(text, notes=""):
    return json.dumps({"translation": text, "notes": notes})


@pytest.mark.unit
def test_index_form_lists_configured_languages(registry, grammar_source):
    client, _, _ = make_client(registry, grammar_source)
    page = client.get("/")
    assert page.status_code == 200
    assert 'value="en"' in page.text and 'value="yopowi"' in page.text and "Yopowi" in page.text
    assert 'name="round_trip"' in page.text


@pytest.mark.unit
def test_api_translate_en_to_target(registry, grammar_source):
    client, llm, logged = make_client(registry, grammar_source, [reply("kid khipkhe nong", "ok")])
    response = client.post("/api/translate", json={"text": "I eat apples.", "source_lang": "en", "target_lang": "yopowi"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["translation"] == "kid khipkhe nong"
    assert body["direction"] == "en_to_target"
    assert body["back_translation"] is None and body["round_trip_score"] is None
    eat = next(e for e in body["entries"] if e["lemma"] == "eat")
    assert eat["candidates"][0]["spelling"] == "khipkhe"
    assert any(r["rule_key"] == "VERB.PRESENT.1SG" and "cha- /ʧa-/" in r["text"] for r in body["rules_used"])
    assert body["oov"] == []
    assert [a["token"] for a in body["analyses"]] == ["kid", "khipkhe", "nong"]
    assert body["validity"] == 1.0
    assert body["model"] == "fake-llm" and body["latency_ms"] >= 0
    assert set(body["timings"]) >= {"parse_ms", "retrieve_ms", "llm_ms"}
    assert body["translation_id"] == 1 and len(logged) == 1


@pytest.mark.unit
def test_api_round_trip_scores(registry, grammar_source):
    client, _, logged = make_client(registry, grammar_source, [reply("kid khipkhe nong"), reply("I eat apples.")])
    body = client.post("/api/translate", json={"text": "I eat apples.", "source_lang": "en", "target_lang": "yopowi", "round_trip": True}).json()
    assert body["back_translation"] == "I eat apples."
    assert body["round_trip_score"] == 1.0
    assert logged[0][1] == 1.0


@pytest.mark.unit
def test_api_target_to_english(registry, grammar_source):
    client, _, _ = make_client(registry, grammar_source, [reply("I took.")])
    body = client.post("/api/translate", json={"text": "kid ndikult", "source_lang": "yopowi", "target_lang": "en"}).json()
    assert body["direction"] == "target_to_en" and body["translation"] == "I took."
    assert any(a["token"] == "ndikult" for a in body["analyses"])


@pytest.mark.unit
@pytest.mark.parametrize("payload", [{"text": "   ", "source_lang": "en", "target_lang": "yopowi"}, {"text": "hi", "source_lang": "en", "target_lang": "klingon"}])
def test_api_bad_input_is_a_friendly_400(registry, grammar_source, payload):
    client, llm, _ = make_client(registry, grammar_source)
    response = client.post("/api/translate", json=payload)
    assert response.status_code == 400
    assert response.json()["error"]
    assert llm.prompts == []


@pytest.mark.unit
def test_api_all_words_oov_is_422_without_calling_the_llm(registry, grammar_source):
    client, llm, _ = make_client(registry, grammar_source)
    response = client.post("/api/translate", json={"text": "Xylophones quantum.", "source_lang": "en", "target_lang": "yopowi"})
    assert response.status_code == 422
    body = response.json()
    assert "dictionary" in body["error"] and {o["term"] for o in body["oov"]} == {"Xylophones", "quantum"}
    assert llm.prompts == []


@pytest.mark.unit
def test_api_llm_down_is_503_not_a_stack_trace(registry, grammar_source):
    client, _, logged = make_client(registry, grammar_source, error=LLMUnavailableError("LM Studio is not reachable at http://x (ConnectError)."))
    response = client.post("/api/translate", json={"text": "I eat apples.", "source_lang": "en", "target_lang": "yopowi"})
    assert response.status_code == 503
    assert "language model" in response.json()["error"].lower()
    assert "Traceback" not in response.text and logged == []


@pytest.mark.unit
def test_api_bad_model_output_is_502(registry, grammar_source):
    client, _, _ = make_client(registry, grammar_source, ["not json", "still not json"])
    response = client.post("/api/translate", json={"text": "I eat apples.", "source_lang": "en", "target_lang": "yopowi"})
    assert response.status_code == 502 and response.json()["error"]


@pytest.mark.unit
def test_ui_submit_renders_result_and_explanation(registry, grammar_source):
    client, _, _ = make_client(registry, grammar_source, [reply("kid khipkhe nong"), reply("I eat apples.")])
    page = client.post("/translate", data={"source_text": "I eat apples.", "source_lang": "en", "target_lang": "yopowi", "round_trip": "on"})
    assert page.status_code == 200
    assert "kid khipkhe nong" in page.text
    assert "How we got this" in page.text
    assert "khipkhe" in page.text and "VERB.PRESENT.1SG" in page.text
    assert "Round-trip score" in page.text and "I eat apples." in page.text


@pytest.mark.unit
def test_ui_error_states(registry, grammar_source):
    client, _, _ = make_client(registry, grammar_source)
    page = client.post("/translate", data={"source_text": " ", "source_lang": "en", "target_lang": "yopowi"})
    assert page.status_code == 400 and "Please enter some text" in page.text
    down, _, _ = make_client(registry, grammar_source, error=LLMUnavailableError("LM Studio is not reachable"))
    page = down.post("/translate", data={"source_text": "I eat apples.", "source_lang": "en", "target_lang": "yopowi"})
    assert page.status_code == 503 and "language model is not available" in page.text.lower()
    page = client.post("/translate", data={"source_text": "Xylophones quantum.", "source_lang": "en", "target_lang": "yopowi"})
    assert page.status_code == 422 and "Xylophones" in page.text


@pytest.mark.unit
def test_health_reports_each_check(registry, grammar_source):
    client, _, _ = make_client(registry, grammar_source)
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok" and set(body["checks"]) == {"database", "registry", "llm", "embeddings"}

    down, _, _ = make_client(registry, grammar_source, checks={"database": lambda: OK, "registry": lambda: OK,
                                               "llm": lambda: {"ok": False, "detail": "connection refused"}, "embeddings": lambda: OK})
    response = down.get("/health")
    assert response.status_code == 503
    assert response.json()["status"] == "degraded" and response.json()["checks"]["llm"]["ok"] is False
    assert down.get("/health/live").status_code == 200


@pytest.mark.unit
def test_api_docs_available(registry, grammar_source):
    client, _, _ = make_client(registry, grammar_source)
    assert client.get("/docs").status_code == 200
    assert "/api/translate" in client.get("/openapi.json").json()["paths"]


# ----------------------------------------------------------------- db: router + logging against Postgres


@pytest.mark.db
def test_router_round_trip_with_db_registry_writes_fact_row(pg_params, pg_conn):
    from pathlib import Path

    from app.analytics import log_translation
    from app.ingestion.run_ingestion import run
    from app.registry import LanguageRegistry
    from app.state import make_logger

    data = Path(__file__).resolve().parents[1] / "data" / "conlang"
    run("yopowi", "Yopowi", data / "YopowiDictionary.csv", data / "Yopowi.vulgar", conn_params=pg_params)
    registry = LanguageRegistry.load(pg_conn, "yopowi")
    llm = FakeLLM([reply("kid khipkhe nong"), reply("I eat apples.")])
    llm.provider = "lmstudio"
    import psycopg2

    from app.grammar import SqlGrammarSource

    grammar = SqlGrammarSource(lambda: psycopg2.connect(**pg_params), "yopowi")
    outcome = TranslationEngine(registry, llm, grammar=grammar).translate("I eat apples.", "en", "yopowi", round_trip=True)
    assert outcome.back_translation == "I eat apples."

    translation_id = make_logger(registry, llm, lambda: psycopg2.connect(**pg_params))(outcome, 1.0)
    with pg_conn.cursor() as cur:
        cur.execute("""SELECT f.direction, f.retrieval_enabled, f.output_text, f.e3_roundtrip, f.oov_count, m.provider, m.model_name
                       FROM fact_translation f JOIN dim_model m USING (model_id) WHERE translation_id = %s""", (translation_id,))
        assert cur.fetchone() == ("en_to_target", True, "kid khipkhe nong", 1.0, 0, "lmstudio", "fake-llm")
    assert callable(log_translation)
