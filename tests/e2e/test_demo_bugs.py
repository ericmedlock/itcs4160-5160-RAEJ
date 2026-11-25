"""Regression tests for the bugs seen in the Nov 23 demo (SCRUM-160). No LLM needed: the Results page reads
committed files and these checks never submit a translation. Selectors are data-testid / role only.

    pytest -m e2e tests/e2e/test_demo_bugs.py
"""

import re
from decimal import ROUND_HALF_UP, Decimal

import pytest

from tests.e2e.conftest import one_decimal

VIEWPORTS = [{"width": 1280, "height": 720}, {"width": 1920, "height": 1080}]


def _math_round(value: float) -> int:
    """JavaScript's Math.round (half up), not Python's round (half to even)."""
    return int(Decimal(repr(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _card(api: dict, card_id: str) -> dict:
    return next(card for card in api["cards"] if card["id"] == card_id)


def _open_results(page, base_url):
    page.goto(base_url + "/results")
    page.get_by_test_id("hero-chrf-en").filter(has_text=re.compile(r"\d")).wait_for()
    page.get_by_role("button", name=re.compile("Show details")).click()


# ---- Bug 1: chrF++ values that come from the same API field must show the same text everywhere ----------

def test_each_chrf_value_reads_the_same_everywhere_it_is_shown(page, base_url):
    api = page.request.get(base_url + "/api/results").json()
    en, yo = _card(api, "headline")["data"]["directions"]
    rag, full = _card(api, "prompting")["data"]["modes"]
    _open_results(page, base_url)

    groups = {  # API value -> every element that shows it
        en["chrf"]: ["hero-chrf-en", "headline-chrf-en"],
        yo["chrf"]: ["hero-chrf-yo", "headline-chrf-yo"],
        rag["chrf"]: ["prompting-chrf-rag"],
        full["chrf"]: ["prompting-chrf-full"],
    }
    shown = {tid: page.get_by_test_id(tid).inner_text().splitlines()[0] for tids in groups.values() for tid in tids}
    expected = {tid: one_decimal(value) for value, tids in groups.items() for tid in tids}
    assert shown == expected


def test_poster_benchmark_tile_shows_no_chrf_and_names_its_benchmark(page, base_url):
    """The 'RAG beats the whole dictionary' tile is from an older benchmark than the headline chrF++. On Monday
    its RAG chrF++ (56.9) sat next to the headline's (67.5). Decision (Nov 25): no chrF++ on that tile."""
    api = page.request.get(base_url + "/api/results").json()
    d = _card(api, "prompting")["data"]
    _open_results(page, base_url)

    tile = page.get_by_test_id("poster-prompting")
    text = tile.inner_text()
    assert "chrF" not in text
    assert f"{_math_round(d['ratios']['tokens'])}×" in text and f"{one_decimal(d['ratios']['latency_median'])}× faster" in text
    assert "benchmark" in text


# ---- Bug 2: a translation request must never end up on the Results page ----------------------------------

def test_focus_starts_in_the_sentence_box(page, base_url):
    """Found on Nov 25: after a load, Tab, Tab, Enter opened /results (the 2nd Tab lands on the nav link)."""
    page.goto(base_url + "/")
    page.wait_for_load_state("networkidle")

    assert page.evaluate("document.activeElement.dataset.testid") == "source-text"


def test_trackpad_swipe_cannot_navigate_back_or_forward(page, base_url):
    """After Results -> Back, a horizontal two-finger swipe (e.g. scrolling the lookup table) is browser
    Forward on macOS and opens /results. Chromium skips swipe navigation when overscroll-behavior-x is none."""
    page.goto(base_url + "/")
    page.get_by_role("link", name="Results", exact=True).click()
    page.wait_for_url(base_url + "/results")
    page.go_back()
    page.wait_for_url(base_url + "/")

    for target in ("document.documentElement", "document.body"):
        assert page.evaluate(f"getComputedStyle({target}).overscrollBehaviorX") == "none", target
    # The wide lookup table scrolls sideways on its own; a swipe that starts there must not chain to navigation.
    assert page.get_by_test_id("lookup-scroll").evaluate("el => getComputedStyle(el).overscrollBehaviorX") == "contain"


# ---- Bug 4: the Translate / Results links stay in the same place on both pages -----------------------------

@pytest.mark.parametrize("viewport", VIEWPORTS, ids=lambda v: f"{v['width']}x{v['height']}")
def test_nav_links_are_in_the_same_place_on_both_pages(page, base_url, viewport):
    page.set_viewport_size(viewport)
    boxes = {}
    for path in ("/", "/results"):
        page.goto(base_url + path)
        page.wait_for_load_state("networkidle")
        boxes[path] = {name: page.get_by_role("link", name=name, exact=True).bounding_box()
                       for name in ("Translate", "Results")}

    assert boxes["/"] == boxes["/results"]
