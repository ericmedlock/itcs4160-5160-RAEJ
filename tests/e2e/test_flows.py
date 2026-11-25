"""Demo flows with /api/translate faked from saved real responses (tests/fixtures/demo/, recorded Nov 25 on
gpt-oss-20b, temperature 0). Deterministic tier: no LLM, same result every run. Selectors: data-testid / role.

    pytest -m e2e tests/e2e/test_flows.py
"""

import json
import re
from pathlib import Path

import pytest

FIXTURES = {p.stem: json.loads(p.read_text()) for p in (Path(__file__).parent.parent / "fixtures" / "demo").glob("*.json")}
BY_TEXT = {f["request"]["text"]: f["response"] for f in FIXTURES.values()}
EXAMPLE_BUTTONS = {"ex1_en": "English → Yopowi: You all ran to the tree.",
                   "ex1_yo": "Yopowi → English: Tsi itkimbikhsa ughotte mbil.",
                   "ex2_en": "English → Yopowi: I eat bread.",
                   "ex2_yo": "Yopowi → English: Kid chakhipkhe ngahki."}


def fake_api(page, calls: list | None = None):
    """Answer /api/translate with the saved response for the request's text (and record the request body)."""
    def handle(route):
        body = route.request.post_data_json
        if calls is not None:
            calls.append(body)
        answer = BY_TEXT.get(body["text"].strip(), FIXTURES["pizza_en"]["response"])
        route.fulfill(status=200, json=answer)
    page.route("**/api/translate", handle)


def open_page(page, base_url):
    page.goto(base_url + "/")
    page.get_by_role("button", name=EXAMPLE_BUTTONS["ex2_en"]).wait_for()


def translate(page):
    page.get_by_test_id("translate-button").click()
    page.get_by_test_id("translate-button").filter(has_text=re.compile("^Translate$")).wait_for()


def shown(page) -> str:
    return page.get_by_test_id("translation").inner_text()


# ---- every demo sentence ------------------------------------------------------------------------------

@pytest.mark.parametrize("name", sorted(EXAMPLE_BUTTONS))
def test_each_working_example_shows_its_translation_and_evidence(page, base_url, name):
    fake_api(page)
    open_page(page, base_url)
    page.get_by_role("button", name=EXAMPLE_BUTTONS[name]).click()
    translate(page)

    answer = FIXTURES[name]["response"]
    assert shown(page) == answer["translated_text"]
    assert page.get_by_test_id("placeholder").is_hidden() and page.get_by_test_id("error").is_hidden()
    expected_label = "English" if FIXTURES[name]["request"]["direction"] == "target_to_en" else "Yopowi"
    assert page.get_by_text(expected_label, exact=True).first.is_visible()
    assert page.get_by_text(f"Grammar rules given to the model ({len(answer['rules'])})").is_visible()


def test_unknown_word_is_tagged_and_counted(page, base_url):
    fake_api(page)
    open_page(page, base_url)
    page.get_by_test_id("source-text").fill("I eat pizza.")
    translate(page)

    assert "[UNK:pizza]" in shown(page)
    assert page.get_by_text("1 unknown word (from lookup or flagged by the model)").is_visible()
    assert page.get_by_role("cell", name="no match").is_visible()


def test_round_trip_back_to_english(page, base_url):
    calls = []
    fake_api(page, calls)
    open_page(page, base_url)
    page.get_by_role("button", name=EXAMPLE_BUTTONS["ex1_en"]).click()
    translate(page)
    yopowi = shown(page)

    page.get_by_test_id("source-text").fill(FIXTURES["ex1_yo"]["request"]["text"])
    page.get_by_text("Detected: Yopowi").wait_for()  # auto-detect flips the direction
    translate(page)

    assert [c["direction"] for c in calls] == ["en_to_target", "target_to_en"]
    assert yopowi == FIXTURES["ex1_en"]["response"]["translated_text"]
    assert shown(page) == FIXTURES["ex1_yo"]["response"]["translated_text"]


# ---- inputs -----------------------------------------------------------------------------------------------

def test_empty_input_sends_nothing(page, base_url):
    calls = []
    fake_api(page, calls)
    open_page(page, base_url)
    page.get_by_test_id("translate-button").click()
    page.wait_for_timeout(500)

    assert calls == []
    assert page.get_by_test_id("source-text").evaluate("e => e.validationMessage")


def test_whitespace_only_says_nothing_to_translate(page, base_url):
    calls = []
    fake_api(page, calls)
    open_page(page, base_url)
    page.get_by_test_id("source-text").fill("   \n\t  ")
    page.get_by_test_id("translate-button").click()

    page.get_by_test_id("error-text").wait_for()
    assert page.get_by_test_id("error-text").inner_text() == "Nothing to translate: enter some words."
    assert calls == []


def test_very_long_input_is_capped_at_500_characters(page, base_url):
    calls = []
    fake_api(page, calls)
    open_page(page, base_url)
    page.get_by_test_id("source-text").fill("The old man walks to the river every morning with his dog. " * 40)
    page.get_by_role("radio", name="English → Yopowi").check(force=True)
    translate(page)

    assert len(page.get_by_test_id("source-text").input_value()) == 500
    assert len(calls) == 1 and len(calls[0]["text"]) == 500
    assert shown(page)


def test_unicode_and_special_characters_reach_the_api_unchanged(page, base_url):
    calls = []
    fake_api(page, calls)
    open_page(page, base_url)
    text = 'Ñandú & "café" — naïve <b>bold</b> 😀 émigré'
    page.get_by_test_id("source-text").fill(text)
    page.get_by_role("radio", name="English → Yopowi").check(force=True)
    translate(page)

    assert calls[0]["text"] == text
    assert shown(page)  # rendered as text; the tag in the input is never parsed as HTML
    assert page.locator("b", has_text="bold").count() == 0


def test_rapid_repeat_submits_each_send_one_request(page, base_url):
    calls = []
    fake_api(page, calls)
    open_page(page, base_url)
    page.get_by_role("button", name=EXAMPLE_BUTTONS["ex2_en"]).click()
    for _ in range(5):
        translate(page)

    assert len(calls) == 5
    assert shown(page) == FIXTURES["ex2_en"]["response"]["translated_text"]


# ---- navigation -------------------------------------------------------------------------------------------

def test_switching_tabs_many_times_lands_on_the_right_page(page, base_url):
    open_page(page, base_url)
    for _ in range(5):
        page.get_by_role("link", name="Results", exact=True).click()
        page.wait_for_url(base_url + "/results")
        page.get_by_role("link", name="Translate", exact=True).click()
        page.wait_for_url(base_url + "/")

    assert page.get_by_role("link", name="Translate", exact=True).get_attribute("aria-current") == "page"
    assert page.get_by_test_id("translate-button").is_enabled()
    assert page.evaluate("document.activeElement.dataset.testid") == "source-text"


def test_back_and_forward_keep_both_pages_working(page, base_url):
    fake_api(page)
    open_page(page, base_url)
    page.get_by_role("link", name="Results", exact=True).click()
    page.get_by_test_id("hero-chrf-en").filter(has_text=re.compile(r"\d")).wait_for()
    page.go_back()
    page.wait_for_url(base_url + "/")
    page.get_by_role("button", name=EXAMPLE_BUTTONS["ex2_en"]).click()
    translate(page)
    assert shown(page) == FIXTURES["ex2_en"]["response"]["translated_text"]

    page.go_forward()
    page.wait_for_url(base_url + "/results")
    assert re.fullmatch(r"\d+\.\d", page.get_by_test_id("hero-chrf-en").inner_text())


def test_reload_after_a_translation_starts_clean(page, base_url):
    fake_api(page)
    open_page(page, base_url)
    page.get_by_role("button", name=EXAMPLE_BUTTONS["ex2_en"]).click()
    translate(page)
    page.reload()
    page.get_by_role("button", name=EXAMPLE_BUTTONS["ex2_en"]).wait_for()

    assert page.get_by_test_id("placeholder").is_visible()
    assert page.get_by_test_id("translation").is_hidden()
    assert page.get_by_test_id("translate-button").is_enabled()
    assert page.get_by_test_id("translate-button").inner_text() == "Translate"
