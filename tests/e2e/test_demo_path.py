"""The executive demo path against the real LLM (live tier, SCRUM-160), with a screenshot at every step.
Screenshots: evaluation/results/sprint5/ui_tests/demo_path/run<N>/. Repeat with RAEJ_DEMO_RUNS (default 1):
    RAEJ_DEMO_RUNS=3 pytest -m "e2e and live" tests/e2e/test_demo_path.py
Fails on any console error or 4xx/5xx response (conftest.no_browser_errors).
"""

import os
import re

import pytest

pytestmark = pytest.mark.live

RUNS = int(os.environ.get("RAEJ_DEMO_RUNS") or 1)
LLM_WAIT_MS = 180_000
EXAMPLE = ("You all ran to the tree.", "Tsi itkimbikhsa ughotte mbil.")  # stable on gpt-oss-20b, temperature 0


def norm(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s\[\]:]", " ", text.lower()).split())


def translate(page):
    page.get_by_test_id("translate-button").click()
    page.get_by_test_id("translate-button").filter(has_text=re.compile("^Translate$")).wait_for(timeout=LLM_WAIT_MS)
    assert page.get_by_test_id("error").is_hidden(), page.get_by_test_id("error-text").inner_text()
    return page.get_by_test_id("translation").inner_text()


@pytest.mark.parametrize("run", range(1, RUNS + 1))
def test_demo_path(page, base_url, out_dir, soft, run):
    shots = out_dir / "demo_path" / f"run{run}"
    shots.mkdir(parents=True, exist_ok=True)

    def shot(step):
        page.screenshot(path=str(shots / f"{step}.png"))

    page.set_viewport_size({"width": 1920, "height": 1080})
    health = page.request.get(base_url + "/health").json()
    assert health["llm"] is True and health["postgres"] is True, health  # a real one-token call

    # 1. Translate page, empty
    page.goto(base_url + "/")
    page.get_by_test_id("placeholder").wait_for()
    shot("01_open")

    # 2. English -> Yopowi with a working example
    page.get_by_role("button", name=f"English → Yopowi: {EXAMPLE[0]}").click()
    yopowi = translate(page)
    assert norm(yopowi) == norm(EXAMPLE[1])
    shot("02_english_to_yopowi")

    # 3. The evidence: the rules sent to the model and how each word was found
    page.get_by_text(re.compile(r"^Show the \d+ rules$")).click()
    shot("03_rules")
    page.get_by_test_id("lookup-scroll").scroll_into_view_if_needed()
    shot("04_lookups")

    # 4. Round trip: the Yopowi output back to English (auto-detect flips the direction)
    page.evaluate("window.scrollTo(0, 0)")
    page.get_by_test_id("source-text").fill(yopowi)
    page.get_by_text("Detected: Yopowi").wait_for()
    english = translate(page)
    assert "tree" in english.lower()
    soft(f"demo run {run}: round trip", norm(EXAMPLE[0]), norm(english))
    shot("05_round_trip")

    # 5. An unknown word is marked [UNK:...]
    page.get_by_test_id("source-text").fill("I eat pizza.")
    page.get_by_text("Detected: English").wait_for()
    unknown = translate(page)
    assert "[UNK:pizza]" in unknown
    assert page.get_by_text("1 unknown word (from lookup or flagged by the model)").is_visible()
    shot("06_unknown_word")

    # 6. Results
    page.get_by_role("link", name="Results", exact=True).click()
    page.get_by_test_id("hero-chrf-en").filter(has_text=re.compile(r"\d")).wait_for()
    shot("07_results")
    page.get_by_role("button", name=re.compile("Show details")).click()
    page.wait_for_timeout(300)
    page.screenshot(path=str(shots / "08_details.png"), full_page=True)
