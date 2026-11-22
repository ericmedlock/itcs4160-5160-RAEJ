"""Records the showcase backup video (SCRUM-160): a 60-90 s happy path, slowed down so a viewer can follow.

English -> Yopowi example, scroll through the lookup table and the rules, the Yopowi -> English round
trip, then the unknown-word case. Saved as demo_backup.webm (plus demo_backup.mp4 if ffmpeg is on PATH)
in evaluation/results/sprint5/ui_tests/, replacing the committed recording, so it runs only when asked:
    RAEJ_RECORD_DEMO=1 pytest -m e2e tests/e2e/test_demo_video.py
"""

import os
import shutil
import subprocess

import pytest

from tests.e2e.conftest import UI, VIEWPORT

PAUSE_MS = 2000  # after each translation and while scrolling
SLOW_MO_MS = 400


def pause(page, ms: int = PAUSE_MS):
    page.wait_for_timeout(ms)


def scroll_to(page, selector: str):
    page.locator(selector).scroll_into_view_if_needed()
    page.evaluate("s => document.querySelector(s).scrollIntoView({behavior: 'smooth', block: 'start'})", selector)
    pause(page)


@pytest.mark.skipif(os.environ.get("RAEJ_RECORD_DEMO") != "1",
                    reason="re-records the committed demo video: set RAEJ_RECORD_DEMO=1")
def test_demo_video(browser_type, base_url, out_dir):
    browser = browser_type.launch(slow_mo=SLOW_MO_MS)
    raw = out_dir / "video_raw"
    context = browser.new_context(viewport=VIEWPORT, record_video_dir=str(raw), record_video_size=VIEWPORT)
    page = context.new_page()
    ui = UI(page, base_url, out_dir, "demo")
    try:
        ui.open()
        pause(page)

        # 1. English -> Yopowi example
        ui.example("en_to_target", "You all ran to the tree.")
        assert ui.submit() == "done"
        assert page.locator("#result").is_visible()
        yopowi = ui.text("#translation")
        pause(page)
        scroll_to(page, "#summary")

        # 2. The evidence: how each word was found, then the grammar rules
        scroll_to(page, "#lookups-block")
        for _ in range(3):
            page.mouse.wheel(0, 250)
            pause(page)
        page.click("#rules-summary")
        scroll_to(page, "#rules-heading")
        for _ in range(6):
            page.mouse.wheel(0, 300)
            pause(page)

        # 3. Round trip: its Yopowi back to English
        page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
        pause(page, 1000)
        page.fill("#text", "")
        page.locator("#text").press_sequentially(yopowi, delay=40)
        pause(page, 1000)  # auto-detect switches the toggle
        if ui.direction() != "target_to_en":
            ui.set_direction("target_to_en")
        assert ui.submit(confirm=True) == "done"
        assert page.locator("#result").is_visible()
        scroll_to(page, "#summary")
        scroll_to(page, "#words-heading")

        # 4. An unknown word
        page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
        pause(page, 1000)
        page.fill("#text", "")
        page.locator("#text").press_sequentially("I eat pizza.", delay=60)
        pause(page, 1000)
        if ui.direction() != "en_to_target":
            ui.set_direction("en_to_target")
        assert ui.submit(confirm=True) == "done"
        assert page.locator("#result").is_visible()
        scroll_to(page, "#summary")
        scroll_to(page, "#lookups-block")
        scroll_to(page, "#misses-block")
        pause(page)
    finally:
        video = page.video
        context.close()
        browser.close()
    webm = out_dir / "demo_backup.webm"
    shutil.move(video.path(), webm)
    shutil.rmtree(raw, ignore_errors=True)
    assert webm.stat().st_size > 0
    if shutil.which("ffmpeg"):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(webm), "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_dir / "demo_backup.mp4")],
                       check=True)
