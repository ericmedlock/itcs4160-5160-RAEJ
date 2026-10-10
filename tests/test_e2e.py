"""Phase 4 e2e: run against the stack started by `docker compose up` (the app service, real LM Studio).

Run from the compose network: docker compose run --rm app pytest -m e2e
"""

import os

import httpx
import pytest

BASE = os.environ.get("RAEJ_E2E_URL", "http://app:8000")
pytestmark = pytest.mark.e2e


@pytest.fixture(scope="module")
def client():
    with httpx.Client(base_url=BASE, timeout=180) as c:
        yield c


def test_health_all_green(client):
    response = client.get("/health")
    body = response.json()
    print("health:", body)
    assert response.status_code == 200 and body["status"] == "ok"
    assert all(check["ok"] for check in body["checks"].values())
    assert body["checks"]["registry"]["counts"]["lexeme"] == 3015


def test_api_en_to_yopowi(client):
    response = client.post("/api/translate", json={"text": "The dog sleeps in the house.", "source_lang": "en", "target_lang": "yopowi"})
    assert response.status_code == 200, response.text
    body = response.json()
    print("en->yo:", body["translation"], body["validity"], body["latency_ms"])
    assert body["translation"].strip() and body["entries"]


def test_api_yopowi_to_en(client):
    response = client.post("/api/translate", json={"text": "nohisu geoche ko khiknawch", "source_lang": "yopowi", "target_lang": "en"})
    assert response.status_code == 200, response.text
    body = response.json()
    print("yo->en:", body["translation"])
    assert body["translation"].strip() and body["analyses"]


def test_ui_form_submits_and_renders(client):
    assert "<form" in client.get("/").text
    page = client.post("/translate", data={"source_text": "I eat bread.", "source_lang": "en", "target_lang": "yopowi", "round_trip": "on"})
    assert page.status_code == 200
    assert "How we got this" in page.text and "Round-trip score" in page.text


def test_empty_input_is_a_friendly_error(client):
    response = client.post("/api/translate", json={"text": "", "source_lang": "en", "target_lang": "yopowi"})
    assert response.status_code == 400 and response.json()["error"] == "Please enter some text to translate."
    page = client.post("/translate", data={"source_text": "", "source_lang": "en", "target_lang": "yopowi"})
    assert page.status_code == 400 and "Please enter some text" in page.text
