"""Word-language detection with the exported weights (SCRUM-134 experiment). No Spark needed."""

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import language_detect

client = TestClient(app)
YOPOWI_SENTENCE = "Al kigch mba gelub akhu ngolt khablodi chu."


def test_ngrams_match_spark_tokens():
    # RegexTokenizer(pattern="") on "^ab$", then NGram (tokens joined by spaces).
    assert language_detect.ngrams("ab") == ["^ a", "a b", "b $", "^ a b", "a b $"]


def test_english_sentence():
    r = language_detect.detect("My computer needs a new password.", "yopowi")
    assert r["language"] == "english"
    assert [w["word"] for w in r["words"]] == ["my", "computer", "needs", "a", "new", "password"]


def test_yopowi_sentence():
    r = language_detect.detect(YOPOWI_SENTENCE, "yopowi")
    assert r["language"] == "yopowi"
    assert r["p_english"] < 0.5


def test_no_words():
    assert language_detect.detect("123 !!", "yopowi") == {"language": None, "p_english": None, "words": []}


def test_probabilities_sum_to_one():
    model = language_detect.load_model("yopowi")
    assert sum(language_detect.word_probabilities("computer", model).values()) == pytest.approx(1.0)


def test_missing_model(tmp_path):
    with pytest.raises(FileNotFoundError, match="model layer"):
        language_detect.detect("hello", "yopowi", model_dir=tmp_path)


def test_unknown_ngram_uses_intercepts_only(tmp_path):
    model = {"labels": ["english", "yopowi"], "intercepts": [0.0, 0.0], "weights": {}}
    (tmp_path / "word_language_yopowi.json").write_text(json.dumps(model), encoding="utf-8")
    r = language_detect.detect("zzz", "yopowi", model_dir=tmp_path)
    assert r["p_english"] == 0.5 and r["language"] == "english"


def test_api_detect_language():
    response = client.post("/api/detect-language", json={"text": YOPOWI_SENTENCE, "lang": "yopowi"})
    assert response.status_code == 200
    body = response.json()
    assert body["language"] == "yopowi"
    assert {"word", "label", "p_english"} <= set(body["words"][0])


def test_api_model_missing_is_503():
    response = client.post("/api/detect-language", json={"text": "hello", "lang": "klingon"})
    assert response.status_code == 503


def test_api_model_missing_names_no_server_path(caplog):
    with caplog.at_level("WARNING", logger="app.api.routes"):
        response = client.post("/api/detect-language", json={"text": "hello", "lang": "klingon"})

    assert response.json() == {"detail": "Language detection is not available for 'klingon'"}
    assert "/" not in response.json()["detail"]
    assert any("klingon" in r.getMessage() for r in caplog.records)  # the details go to the server log


def test_api_rejects_path_like_lang():
    response = client.post("/api/detect-language", json={"text": "hello", "lang": "../x"})
    assert response.status_code == 422


def test_page_calls_detect_language():
    page = client.get("/").text
    assert 'fetch("/api/detect-language"' in page
    assert '<p class="meta" id="detected" hidden></p>' in page
