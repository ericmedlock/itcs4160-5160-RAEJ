"""Translate page states (SCRUM-160, Nov 25 polish): empty state, busy button, friendly errors, time limit.
/api/translate is faked with page.route, so no LLM is needed and the results are the same every run.
Selectors are data-testid / role only.

    pytest -m e2e tests/e2e/test_ui_states.py
"""

import json
import re
from pathlib import Path

import pytest

ANSWER = json.loads((Path(__file__).parent.parent / "fixtures" / "translate_pizza.json").read_text())
RAW = re.compile(r"[{}\[\]]|Traceback|HTTP \d|Error:")  # what must never be in the friendly message


def _open(page, base_url):
    page.goto(base_url + "/")
    page.get_by_role("button", name="English → Yopowi: I eat bread.").wait_for()


def _translate(page, text="I eat pizza."):
    page.get_by_test_id("source-text").fill(text)
    page.get_by_test_id("translate-button").click()


def _wait_for(page, routes: list, timeout_ms: int = 5000):
    """Wait until a held /api/translate request has arrived (the language check runs first)."""
    for _ in range(timeout_ms // 50):
        if routes:
            return routes[0]
        page.wait_for_timeout(50)
    raise AssertionError("no /api/translate request")


def test_empty_state_then_result(page, base_url):
    page.route("**/api/translate", lambda route: route.fulfill(status=200, json=ANSWER))
    _open(page, base_url)

    assert page.get_by_test_id("placeholder").is_visible()
    _translate(page)
    page.get_by_test_id("translation").filter(has_text="kid").wait_for()
    assert page.get_by_test_id("placeholder").is_hidden()
    assert page.get_by_test_id("translation").inner_text() == ANSWER["translated_text"]


def test_button_is_disabled_and_says_translating_while_busy(page, base_url):
    pending = []
    page.route("**/api/translate", lambda route: pending.append(route))
    _open(page, base_url)
    _translate(page)

    button = page.get_by_test_id("translate-button")
    page.wait_for_function("() => document.querySelector('[data-testid=translate-button]').disabled")
    assert button.is_disabled() and "Translating…" in button.inner_text()
    assert button.get_attribute("aria-busy") == "true"
    assert page.get_by_role("status").is_visible()

    _wait_for(page, pending).fulfill(status=200, json=ANSWER)
    page.get_by_test_id("translation").filter(has_text="kid").wait_for()
    assert button.is_enabled() and button.inner_text() == "Translate"
    assert button.get_attribute("aria-busy") == "false"


def test_double_click_sends_one_request(page, base_url):
    calls = []
    page.route("**/api/translate", lambda route: calls.append(route) or route.fulfill(status=200, json=ANSWER))
    _open(page, base_url)
    page.get_by_test_id("source-text").fill("I eat pizza.")
    page.get_by_test_id("translate-button").dblclick()
    page.get_by_test_id("translation").filter(has_text="kid").wait_for()
    page.wait_for_timeout(500)

    assert len(calls) == 1


def test_still_working_hint_then_friendly_time_limit(page, base_url):
    page.clock.install()
    held = []
    page.route("**/api/translate", lambda route: held.append(route))  # never answers
    _open(page, base_url)
    _translate(page)
    status = page.get_by_role("status")
    status.wait_for()
    _wait_for(page, held)  # the timers start once the request is sent

    page.clock.run_for(16_000)
    assert "Still working" in status.inner_text()
    page.clock.run_for(330_000)
    error = page.get_by_test_id("error-text")
    error.wait_for()
    assert error.inner_text().startswith("The model took too long to answer (over 6 minutes)")
    assert page.get_by_test_id("translate-button").is_enabled()


@pytest.mark.parametrize("status, body, starts", [
    (503, {"detail": "LLM server unreachable (lmstudio)"}, "The translation model isn't answering right now."),
    (503, {"detail": "Database unavailable"}, "The dictionary database isn't reachable right now."),
    (503, {"detail": "Retrieval unavailable: database or embedding server down"},
     "The dictionary database isn't reachable right now."),
    (500, {"detail": "Configuration error: LLM_MODEL is not set"}, "Something went wrong on the server."),
    (500, {"detail": "LLM rejected the request (lmstudio): the prompt may be longer than the model's loaded "
                     "context window"}, "The model refused this request. Try a shorter sentence."),
    (502, None, "The server gave an unexpected answer."),
], ids=["llm_down", "db_down", "retrieval_down", "server_error", "llm_rejected", "bad_gateway"])
@pytest.mark.allows_errors  # fakes 5xx responses
def test_errors_are_plain_language_with_details_tucked_away(page, base_url, status, body, starts):
    page.route("**/api/translate", lambda route: route.fulfill(status=status, body="" if body is None else json.dumps(body),
                                                               content_type="application/json"))
    _open(page, base_url)
    _translate(page)
    error = page.get_by_test_id("error-text")
    error.wait_for()

    assert error.inner_text().startswith(starts)
    assert not RAW.search(error.inner_text()), error.inner_text()
    if body:  # the server's own words are kept, collapsed, for the team
        details = page.get_by_text("Technical details")
        assert details.is_visible() and page.get_by_text(body["detail"]).is_hidden()
        details.click()
        assert page.get_by_text(body["detail"]).is_visible()
    assert page.get_by_test_id("translate-button").is_enabled()


@pytest.mark.allows_errors  # fakes a refused connection
def test_network_failure_is_plain_language(page, base_url):
    page.route("**/api/translate", lambda route: route.abort("connectionrefused"))
    _open(page, base_url)
    _translate(page)
    error = page.get_by_test_id("error-text")
    error.wait_for()

    assert error.inner_text() == "Can't reach the translator. Check that the app is running, then try again."


def test_unreadable_model_reply_is_plain_language(page, base_url):
    fallback = {**ANSWER, "translated_text": "", "is_fallback": True, "fallback_code": "llm_bad_reply",
                "fallback_reason": "LLM reply was not valid JSON after 2 attempts"}
    page.route("**/api/translate", lambda route: route.fulfill(status=200, json=fallback))
    _open(page, base_url)
    _translate(page)
    error = page.get_by_test_id("error-text")
    error.wait_for()

    assert error.inner_text().startswith("No translation: the model's answer couldn't be read.")
    assert "JSON" not in error.inner_text()



@pytest.mark.allows_errors  # fakes 5xx responses
def test_whole_dictionary_refused_says_why(page, base_url):
    """Nov 25: full mode with the model at 8,192 context read as "model isn't answering"; now it says why."""
    detail = "LLM rejected the request (lmstudio): the prompt may be longer than the model's loaded context window"
    page.route("**/api/translate", lambda route: route.fulfill(status=500, json={"detail": detail}))
    _open(page, base_url)
    page.get_by_text("Full: whole dictionary").click()
    _translate(page)
    error = page.get_by_test_id("error-text")
    error.wait_for()

    assert error.inner_text().startswith("The model refused this request: whole-dictionary mode needs")
    assert not RAW.search(error.inner_text())


def test_translating_shows_before_the_language_check_answers(page, base_url):
    """Nov 25 review: the busy state waited for /api/detect-language; now it shows on the click."""
    held = []
    page.route("**/api/translate", lambda route: route.fulfill(status=200, json=ANSWER))
    _open(page, base_url)
    page.get_by_test_id("source-text").fill("I eat pizza.")
    page.wait_for_timeout(600)  # let the typing-triggered check finish first
    page.route("**/api/detect-language", lambda route: held.append(route))  # the submit's check hangs
    page.get_by_test_id("translate-button").click()

    page.wait_for_function("() => document.querySelector('[data-testid=translate-button]').disabled")
    assert "Translating…" in page.get_by_test_id("translate-button").inner_text()
    assert held  # still waiting on the language check
    held[0].fulfill(status=200, json={"language": "english", "p_english": 0.9, "words": []})
    page.get_by_test_id("translation").filter(has_text="kid").wait_for()


def test_a_stuck_language_check_does_not_block_translating(page, base_url):
    page.route("**/api/translate", lambda route: route.fulfill(status=200, json=ANSWER))
    page.route("**/api/detect-language", lambda route: None)  # never answers
    _open(page, base_url)
    _translate(page)

    page.get_by_test_id("translation").filter(has_text="kid").wait_for(timeout=8000)  # gives up after 3 s
