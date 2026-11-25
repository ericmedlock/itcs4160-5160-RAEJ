"""The web UI end to end, the way a visitor uses it (SCRUM-160). See conftest.py for how to run.

HARD checks are asserts. SOFT checks (exact model output) are recorded with soft(...), never failed on.
"""

import re

import pytest

pytestmark = pytest.mark.live  # every test here calls the real LLM (some also fake a failure)

EXAMPLES = [("You all ran to the tree.", "Tsi itkimbikhsa ughotte mbil."),
            ("I eat bread.", "Kid chakhipkhe ngahki.")]


def norm(text: str) -> str:
    """Lower case, no punctuation, single spaces: how exact text is compared (SOFT checks only)."""
    return " ".join(re.sub(r"[^\w\s\[\]:]", " ", text.lower()).split())


def assert_translated(ui, direction: str):
    """HARD: a translation and its panels are shown, no error or fallback."""
    page = ui.page
    assert page.locator("#error").is_hidden(), ui.text("#error")
    assert page.locator("#result").is_visible()
    output = ui.text("#translation")
    assert output
    assert re.fullmatch(r"\d+\.\d s", ui.text("#stat-time"))
    assert ui.text("#latency").startswith("Latency: ")
    heading = "Words used (English → Yopowi)" if direction == "en_to_target" else "Words used (Yopowi → English)"
    assert ui.text("#words-heading") == heading
    rules = int(ui.text("#stat-rules"))
    assert rules > 0 and ui.text("#rules-heading").endswith(f"({rules})")
    if direction == "en_to_target":
        assert page.locator("#lookups-block").is_visible()
        assert page.locator("#lookups tr").count() > 0
    else:
        assert page.locator("#lookups-block").is_hidden()
    return output


def test_01_page_load(ui):
    ui.open()
    assert ui.page.title()
    assert ui.direction() in ("en_to_target", "target_to_en")
    assert ui.page.locator("#examples button").count() == 4
    ui.page.wait_for_timeout(1000)  # let the startup fetches (gold sentences, detection) finish
    ui.shot("loaded")
    assert ui.console_errors == []


def test_02_example_buttons(ui, soft):
    ui.open()
    for en, yo in EXAMPLES:
        for direction, text, expected in (("en_to_target", en, yo), ("target_to_en", yo, en)):
            ui.example(direction, text)
            assert ui.direction() == direction
            assert ui.page.input_value("#text") == text
            assert ui.submit() == "done"
            output = assert_translated(ui, direction)
            ui.shot(f"{direction}_{text[:12].strip().replace(' ', '_')}")
            soft(f"{direction}: {text}", norm(expected), norm(output))
    assert ui.console_errors == []


def test_03_round_trip(ui, soft):
    ui.open()
    en = EXAMPLES[0][0]
    ui.example("en_to_target", en)
    assert ui.submit() == "done"
    yopowi = assert_translated(ui, "en_to_target")
    ui.page.fill("#text", yopowi)
    ui.page.wait_for_timeout(800)  # auto-detect may switch the toggle first
    if ui.direction() != "target_to_en":
        ui.set_direction("target_to_en")
    assert ui.submit(confirm=True) == "done"
    back = assert_translated(ui, "target_to_en")
    ui.shot("back_to_english")
    soft("round trip", norm(en), norm(back), note=f"via: {yopowi}")


def test_04_unknown_word(ui, soft):
    ui.open()
    ui.page.fill("#text", "I eat pizza.")
    ui.page.wait_for_timeout(800)
    if ui.direction() != "en_to_target":
        ui.set_direction("en_to_target")
    assert ui.submit(confirm=True) == "done"
    output = assert_translated(ui, "en_to_target")
    ui.shot("pizza")
    assert ui.page.locator("#misses-block").is_visible()
    assert "pizza" in [m.lower() for m in ui.items("#misses")]
    marked = "[unk:pizza]" in output.lower()
    warned = ui.page.locator("#check-warnings").is_visible()
    # HARD: no silent invention: the output marks pizza as unknown, or the output check warns.
    assert marked or warned, output
    soft("output marks pizza as [UNK:pizza]", "yes", "yes" if marked else "no",
         note=output if marked else f"output-check warning instead: {ui.text('#check-warnings')}")


def test_05_direction_guard(ui):
    ui.open()
    ui.page.fill("#text", EXAMPLES[1][1])
    ui.page.wait_for_timeout(800)  # auto-detect switches the toggle to Yopowi -> English
    ui.set_direction("en_to_target")  # the visitor overrides it
    assert ui.submit() == "warned"
    assert ui.page.locator("#dir-confirm").is_visible()
    assert "looks like Yopowi" in ui.text("#dir-warning-text")
    ui.page.wait_for_timeout(1000)
    assert ui.translate_calls == []  # nothing sent yet
    ui.shot("warning")
    before = len(ui.translate_calls)
    ui.page.click("#dir-confirm")
    ui.page.wait_for_function("() => document.getElementById('busy').hidden === false || "
                              "document.getElementById('result').hidden === false")
    ui.page.wait_for_selector("#busy", state="hidden", timeout=300_000)
    assert len(ui.translate_calls) == before + 1
    assert ui.page.locator("#result").is_visible() or ui.page.locator("#error").is_visible()


def test_06_auto_detect(ui):
    ui.open()
    ui.set_direction("target_to_en")
    ui.page.fill("#text", "The children are playing in the garden.")
    ui.page.wait_for_selector("#detected", state="visible")
    assert ui.direction() == "en_to_target"
    assert ui.text("#detected").startswith("Detected: English")
    ui.shot("english")
    ui.page.fill("#text", EXAMPLES[0][1])
    ui.page.wait_for_function("() => document.querySelector('input[name=direction]:checked').value"
                              " === 'target_to_en'")
    ui.page.wait_for_selector("#detected", state="visible")
    assert ui.text("#detected").startswith("Detected: Yopowi")
    ui.shot("yopowi")


def test_07_gold_sentence_and_evidence(ui, soft):
    ui.open()
    ui.set_direction("en_to_target")
    select = ui.page.locator("#gold-sentence")
    select.wait_for(state="visible")
    assert select.locator("option").count() > 1
    select.select_option(index=2)
    sentence = ui.page.input_value("#text")
    assert sentence
    ui.page.wait_for_timeout(800)
    assert ui.submit(confirm=True) == "done"
    output = assert_translated(ui, "en_to_target")
    assert ui.page.locator("#gold-block").is_visible()
    ui.page.click("#gold-toggle")
    assert ui.page.locator("#gold").is_visible()
    reference = ui.text("#gold-ref")
    assert reference and ui.text("#gold-ours") == output
    assert ui.text("#gold-label").startswith("Gold reference (gs-")
    assert ui.page.locator("#gold-words tr").count() > 0
    ui.shot("gold_compare")
    soft(f"gold: {sentence}", norm(reference), norm(output))


def test_08_edge_inputs(ui, soft):
    ui.open()
    # Empty: the browser's required-field check stops the submit; nothing is sent, nothing breaks.
    ui.page.fill("#text", "")
    ui.page.click("#go")
    ui.page.wait_for_timeout(500)
    assert ui.translate_calls == []
    assert ui.page.eval_on_selector("#text", "e => e.validationMessage")
    ui.shot("empty")

    # About 2,000 characters (Ryan's system_eval case): the box caps input at 500 characters.
    long_text = ("The old man walks to the river every morning with his dog. " * 34)[:2000]
    ui.page.fill("#text", long_text)
    kept = len(ui.page.input_value("#text"))
    assert kept <= 500
    ui.page.wait_for_timeout(800)
    if ui.direction() != "en_to_target":
        ui.set_direction("en_to_target")
    assert ui.submit(confirm=True) == "done"
    shown = ui.text("#translation") if ui.page.locator("#result").is_visible() else ui.text("#error")
    assert shown
    assert ui.page.locator("#go").is_enabled()
    ui.shot("long_input")
    soft("2,000-character input", None, f"the box kept {kept} characters; the page showed: {shown[:120]}")
    assert not [e for e in ui.console_errors if e.startswith("pageerror")]


def test_08b_punctuation_only(ui):
    ui.open()
    ui.page.fill("#text", "?!...")
    ui.page.wait_for_timeout(800)
    ui.page.click("#go")
    ui.page.wait_for_selector("#error", state="visible")
    assert ui.text("#error") == "Nothing to translate: enter some words."
    assert ui.page.locator("#result").is_hidden()
    assert ui.translate_calls == []  # stopped in the page, before the API
    assert ui.page.locator("#go").is_enabled()
    ui.shot("punctuation")
    # The server answers the same if the request still arrives (no_words fallback).
    reply = ui.page.request.post(ui.base_url + "/api/translate",
                                 data={"text": "?!...", "direction": "en_to_target", "lang": "yopowi"}).json()
    assert reply["fallback_code"] == "no_words"
    assert reply["fallback_reason"] == "Nothing to translate: enter some words."


def reply_with(body: dict):
    """A route handler that answers /api/translate with `body` (200)."""
    return lambda route: route.fulfill(status=200, json=body)


def test_08c_never_a_blank_result(ui):
    """An empty translation never shows as a blank result: the server's fallback and an empty 200 both read as text."""
    ui.open()
    page = ui.page
    ui.example("en_to_target", EXAMPLES[1][0])
    empty = {"translated_text": "", "direction": "en_to_target", "is_fallback": False, "words_used": [],
             "rules_used": [], "unknown_words": [], "lookups": []}
    fallback = {**empty, "is_fallback": True, "fallback_code": "empty_translation",
                "fallback_reason": "The model returned an empty translation 2 times; try again or rephrase"}
    for body, expected in ((fallback, "No translation: The model returned an empty translation"),
                           (empty, "No translation: the model returned an empty translation.")):
        page.route("**/api/translate", reply_with(body))
        assert ui.submit() == "done"
        assert page.locator("#result").is_hidden()
        assert ui.text("#error").startswith(expected)
        page.unroute("**/api/translate")
    ui.shot("empty_translation")

@pytest.mark.allows_errors  # fakes a 500
def test_09_server_errors(ui):
    ui.open()
    page = ui.page
    page.route("**/api/translate", lambda route: route.fulfill(status=500, json={"detail": "Server exploded"}))
    ui.example("en_to_target", EXAMPLES[1][0])
    assert ui.submit() == "done"
    # Nov 25: a plain-language message; the server's own text only under "Technical details".
    assert page.locator("#error").is_visible()
    assert ui.text("#error-text") == "Something went wrong on the server. Please try again."
    assert ui.text("#error-detail-text") == "Server exploded"
    assert page.locator("#go").is_enabled()
    ui.shot("http_500")

    page.unroute("**/api/translate")
    page.route("**/api/translate", lambda route: route.abort("timedout"))
    assert ui.submit() == "done"
    assert ui.text("#error-text").startswith("Can't reach the translator")
    assert page.locator("#go").is_enabled()
    ui.shot("timeout")

    page.unroute("**/api/translate")  # still usable: the real server answers
    assert ui.submit() == "done"
    assert_translated(ui, "en_to_target")
    ui.shot("recovered")


def test_10_repeatability(ui, soft):
    ui.open()
    en, yo = EXAMPLES[0]
    ui.example("en_to_target", en)
    outputs = []
    for _ in range(3):
        assert ui.submit() == "done"
        outputs.append(assert_translated(ui, "en_to_target"))
    ui.shot("third_run")
    assert len(set(outputs)) == 1, outputs
    soft("repeatability x3", norm(yo), norm(outputs[0]))
