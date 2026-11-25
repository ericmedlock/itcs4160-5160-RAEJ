"""Tests for the web pages: the sentence page at / and the word lookup at /lookup."""

from fastapi.testclient import TestClient

from app.api import routes as api
from app.controller import translator
from app.llm.base import LLMClient, LLMReply
from app.main import app
from app.models.schemas import Lexeme, TranslationResult, WordUsed
from app.prompting import builder

client = TestClient(app)


def test_root_serves_the_sentence_page() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    page = response.text
    assert '<textarea id="text"' in page and 'maxlength="500"' in page
    assert 'fetch("/api/translate"' in page
    # SCRUM-130: the direction comes from the toggle; English -> Yopowi stays the default.
    assert '<input type="radio" name="direction" value="en_to_target" checked>' in page
    assert 'direction: sent, lang: "yopowi"' in page
    assert 'href="/lookup"' in page


def test_sentence_page_has_a_direction_toggle_for_both_directions() -> None:
    page = client.get("/").text

    assert "English → Yopowi" in page and "Yopowi → English" in page
    assert '<input type="radio" name="direction" value="target_to_en">' in page
    # Label, placeholder and subtitle switch with the direction.
    assert 'label: "English sentence"' in page and 'label: "Yopowi sentence"' in page
    assert "Al kigch mba gelub akhu ngolt khablodi chu." in page
    assert '$("subtitle").textContent = d.subtitle' in page
    # The direction sent is the selected one, read when the form is submitted.
    assert "const sent = direction();" in page
    assert """document.querySelector('input[name="direction"]:checked').value""" in page
    # The preliminary note shows only for Yopowi -> English results.
    assert "Preliminary: words are matched by whole spelling" in page
    assert '$("preliminary").hidden = sent !== "target_to_en"' in page


def test_sentence_page_has_a_rag_full_toggle_and_no_unescaped_output() -> None:
    page = client.get("/").text

    # SCRUM-127 reverses the earlier "RAG only, no mode selector" rule: a RAG / Full
    # toggle, RAG checked, sent as `mode`. The only <select> is still the gold-sentence list.
    assert page.count("<select") == 1 and '<select id="gold-sentence"' in page
    assert '<input type="radio" name="mode" value="rag" checked>' in page
    assert '<input type="radio" name="mode" value="full">' in page
    assert "mode: sentMode" in page
    assert "prompt_version" not in page
    assert "innerHTML" not in page  # LLM output goes in with textContent only



def test_sentence_page_has_the_evidence_panel() -> None:
    """SCRUM-138: summary box, lookup table, rules given to the model, gold comparison."""
    page = client.get("/").text

    # Summary box: the translation next to four numbers, plus the unknown-words warning badge.
    assert 'id="summary"' in page and 'id="translation"' in page
    for label in ("words retrieved", "grammar rules given to the model", "unknown words", "time"):
        assert f"<dt>{label}</dt>" in page
    assert '<span class="badge warn" id="unknown-badge" hidden>' in page
    assert "unknown word${unknown === 1 ? \"\" : \"s\"}" in page
    assert "(from lookup or flagged by the model)" in page  # unknown_words mixes both
    # How each English word was found: hidden when lookups is empty.
    assert "How each English word was found" in page and 'id="lookup-table"' in page
    assert '$("lookups-block").hidden = lookups.length === 0' in page
    assert "Skipped by design: function words the target language marks with grammar instead of separate words." in page
    # Rules: new heading with the count, collapsed by default, a badge per source.
    assert "Grammar rules used" not in page
    assert "`Grammar rules given to the model (${rules.length})`" in page
    assert '<details id="rules-details">' in page and '$("rules-details").open = false' in page
    assert '"badge team" : "badge vulgar"' in page
    # Gold comparison: the button shows only when gold is set.
    assert 'id="gold-toggle"' in page and "Compare with the gold reference" in page
    assert '$("gold-block").hidden = !gold' in page and 'id="gold-words"' in page


def test_evidence_panel_keeps_the_fallback_path_and_honest_labels() -> None:
    page = client.get("/").text.lower()

    # Fallbacks still go to the error box as "No translation: <reason>"; no fallback badge. (Nov 25: the
    # unreadable-JSON fallback reads in plain words, its reason under "Technical details".)
    assert "else if (body.fallback_code) showerror(...fallbackmessage(body));" in page
    assert 'return ["no translation: " + body.fallback_reason, null];' in page
    # Rules are "given to the model", never "verified" or "applied".
    # (the output check's own `unverified_words` field, which says nothing about rules, is the one exception)
    assert "verified" not in page.replace("unverified", "") and "applied" not in page

def test_sentence_page_has_the_gold_sentence_dropdown() -> None:
    """SCRUM-154: a list that fills the box with a gold sentence, filled from /api/gold-sentences."""
    page = client.get("/").text

    assert '<select id="gold-sentence" aria-label="Try a gold sentence" hidden>' in page
    assert '<option value="">Try a gold sentence…</option>' in page
    assert 'fetch("/api/gold-sentences")' in page
    assert "option.textContent = `${s.id} · ${s.en}`" in page
    assert '$("text").value = direction() === "target_to_en" ? s.yo : s.en;' in page
    assert '$("text").dispatchEvent(new Event("input"));' in page


def test_lookup_serves_the_word_page_and_posts_to_translate() -> None:
    response = client.get("/lookup")

    assert response.status_code == 200
    assert '<form method="post" action="/translate">' in response.text
    assert '<select id="word" name="word">' in response.text


class FakeLLM(LLMClient):
    provider, model = "lmstudio", "fake"

    def generate(self, messages):
        return LLMReply('{"translation": "Yald.", "unknown_words": [], "notes": ""}', "fake")


def test_translator_fills_words_with_spelling_and_gloss(monkeypatch) -> None:
    monkeypatch.setattr(builder.dictionary_service, "get_lang_name", lambda lang: "Yopowi")
    monkeypatch.setattr(builder.grammar_service, "get_rules_by_kind", lambda kind, lang: [])
    words = [Lexeme(spelling="gakhku", ipa="x", pos_code="v", raw_english="drink", sense_count=1, source_row_hash="h"),
             Lexeme(spelling="yald", ipa="x", pos_code="n", raw_english="water; rain; shower", sense_count=3,
                    source_row_hash="h")]
    run = translator.translate("Water.", "en_to_target", words, [], lang="yopowi", llm=FakeLLM())

    assert run.result.words == [WordUsed(spelling="gakhku", gloss="drink"),
                                WordUsed(spelling="yald", gloss="water; rain; shower")]
    assert run.result.words_used == ["gakhku", "yald"]  # unchanged alongside words


def test_api_response_carries_words(monkeypatch) -> None:
    result = TranslationResult(translated_text="Yald.", direction="en_to_target", words_used=["yald"],
                               words=[WordUsed(spelling="yald", gloss="water; rain; shower")])
    monkeypatch.setattr(api.dictionary_service, "get_lang_name", lambda lang: "Yopowi")
    monkeypatch.setattr(api, "get_llm_client", lambda: FakeLLM())
    monkeypatch.setattr(api.pipeline, "route", lambda request, *, mode="rag", llm: result)
    response = client.post("/api/translate", json={"text": "Water.", "direction": "en_to_target", "lang": "yopowi"})

    assert response.status_code == 200
    assert response.json()["words"] == [{"spelling": "yald", "gloss": "water; rain; shower"}]


def test_sentence_page_has_working_example_buttons() -> None:
    """Two checked examples, each as an English -> Yopowi button and its Yopowi -> English round trip."""
    page = client.get("/").text

    assert 'id="examples"' in page and "Working examples" in page
    for sentence in ("You all ran to the tree.", "Tsi itkimbikhsa ughotte mbil.",
                     "I eat bread.", "Kid chakhipkhe ngahki."):
        assert sentence in page
    assert "useExample(text, dir)" in page


def test_both_pages_load_the_shared_stylesheet_and_header() -> None:
    css = client.get("/static/app.css")
    assert css.status_code == 200 and css.headers["content-type"].startswith("text/css")
    assert "overscroll-behavior-x: none" in css.text
    headers = []
    for path in ("/", "/results"):
        page = client.get(path).text
        assert '<link rel="stylesheet" href="/static/app.css">' in page
        head = page[page.index('<header class="site-head">'):page.index("</header>")]
        headers.append(head.replace(' aria-current="page"', ""))
    assert headers[0] == headers[1]  # same header markup on both pages, apart from the current page
