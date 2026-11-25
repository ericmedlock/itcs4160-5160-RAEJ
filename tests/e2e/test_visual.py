"""Visual regression (SCRUM-160): screenshots of the deterministic tier compared with baseline PNGs.

Baselines come only from faked /api/translate answers (tests/fixtures/demo/), never live model output, and the
changing numbers (time, latency) are masked. They are MACHINE-SPECIFIC: fonts and anti-aliasing differ between
machines, so they were made on Eric's Mac (see visual_baselines/meta.json) and the test skips elsewhere.
    pytest -m e2e tests/e2e/test_visual.py                          # compare
    RAEJ_UPDATE_VISUAL=1 pytest -m e2e tests/e2e/test_visual.py     # rewrite the baselines (after a deliberate UI change)
On a failure the actual screenshot and a diff image are saved in evaluation/results/sprint5/ui_tests/visual/.
"""

import json
import os
import platform
from pathlib import Path

import pytest
from PIL import Image, ImageChops

from tests.e2e.test_flows import FIXTURES, open_page, translate

BASELINES = Path(__file__).parent / "visual_baselines"
UPDATE = os.environ.get("RAEJ_UPDATE_VISUAL") == "1"
VIEWPORTS = [(1920, 1080), (1280, 720)]
PIXEL_THRESHOLD = 24       # a channel difference up to this counts as the same pixel (anti-aliasing)
MAX_CHANGED = 0.002        # fail if more than 0.2% of the pixels changed


def machine(browser) -> dict:
    return {"platform": platform.system(), "machine": platform.machine(), "chromium": browser.version}


@pytest.fixture(scope="module")
def baseline_check(browser):
    meta_file = BASELINES / "meta.json"
    if UPDATE:
        BASELINES.mkdir(exist_ok=True)
        meta_file.write_text(json.dumps(machine(browser), indent=1) + "\n")
    elif not meta_file.exists():
        pytest.skip("no visual baselines: run with RAEJ_UPDATE_VISUAL=1 on the baseline machine")
    elif json.loads(meta_file.read_text()) != machine(browser):
        pytest.skip(f"visual baselines are machine-specific ({meta_file.read_text().strip()}); this is {machine(browser)}")


def view_translate_empty(page, base_url):
    open_page(page, base_url)
    return []


def view_translate_result(page, base_url):
    answer = FIXTURES["pizza_en"]["response"]
    page.route("**/api/translate", lambda route: route.fulfill(status=200, json=answer))
    open_page(page, base_url)
    page.get_by_test_id("source-text").fill("I eat pizza.")
    page.get_by_text("Detected: English").wait_for()
    translate(page)
    page.evaluate("window.scrollTo(0, 0)")
    return [page.get_by_test_id("stat-time"), page.get_by_test_id("latency")]


def view_results(page, base_url):
    page.goto(base_url + "/results")
    page.get_by_test_id("hero-chrf-en").wait_for()
    page.wait_for_load_state("networkidle")
    return []


VIEWS = {"translate_empty": view_translate_empty, "translate_result": view_translate_result, "results": view_results}


@pytest.mark.parametrize("width, height", VIEWPORTS, ids=lambda v: str(v))
@pytest.mark.parametrize("view", sorted(VIEWS))
def test_screen_matches_baseline(page, base_url, out_dir, baseline_check, view, width, height):
    page.set_viewport_size({"width": width, "height": height})
    masks = VIEWS[view](page, base_url)
    page.mouse.move(0, 0)  # no hover styles
    page.wait_for_timeout(300)
    name = f"{view}_{width}x{height}.png"
    shot = page.screenshot(mask=masks, animations="disabled", caret="hide")

    if UPDATE:
        (BASELINES / name).write_bytes(shot)
        return
    save = out_dir / "visual"
    save.mkdir(exist_ok=True)
    (save / name).write_bytes(shot)
    actual, expected = Image.open(save / name).convert("RGB"), Image.open(BASELINES / name).convert("RGB")
    assert actual.size == expected.size, f"{name}: size {actual.size} vs baseline {expected.size}"
    diff = ImageChops.difference(actual, expected)
    changed = sum(diff.convert("L").histogram()[PIXEL_THRESHOLD + 1:])
    ratio = changed / (actual.size[0] * actual.size[1])
    if ratio > MAX_CHANGED:
        diff.point(lambda v: 255 if v > PIXEL_THRESHOLD else 0).save(save / name.replace(".png", "__diff.png"))
    assert ratio <= MAX_CHANGED, f"{name}: {ratio:.2%} of pixels changed (limit {MAX_CHANGED:.1%}); diff in {save}"
