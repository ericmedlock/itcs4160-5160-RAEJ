"""Browser tests of the web UI (SCRUM-160), run against a running app with Playwright + Chromium.

    pip install -r requirements-e2e.txt && python -m playwright install chromium
    pytest -m e2e tests/e2e          # app up (docker compose up -d), LLM loaded

Skipped unless selected with `-m e2e`. RAEJ_E2E_BASE_URL sets the app URL (default http://localhost:8000).
Two tiers:
    pytest -m "e2e and not live" tests/e2e   # deterministic: /api/translate is faked; run on every change
    pytest -m "e2e and live" tests/e2e       # live: the real LLM (temperature 0), a small smoke set
Every test that uses `page` fails on a console error or a 4xx/5xx response (no_browser_errors below)
unless marked @pytest.mark.allows_errors.
Two kinds of check: HARD ones are asserts; SOFT ones (exact model output, which can drift across model
reloads) are recorded with `soft(...)` and written to the report, never failed on. Screenshots, soft
results and the report go to evaluation/results/sprint5/ui_tests/ (git-ignored):
  - the report is ui_test_report_latest.md; RAEJ_UPDATE_REPORT=1 writes the committed ui_test_report.md instead;
  - the demo video (test_demo_video.py) is recorded only with RAEJ_RECORD_DEMO=1.
"""

import json
import os
import time
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest

pytest.importorskip("playwright", reason="pip install -r requirements-e2e.txt")

OUT = Path(__file__).resolve().parents[2] / "evaluation" / "results" / "sprint5" / "ui_tests"
VIEWPORT = {"width": 1280, "height": 800}
TRANSLATE_TIMEOUT_S = 300  # a 500-character input can take minutes on a local model

_soft: list[dict] = []
_outcomes: dict[str, str] = {}


def one_decimal(value: float) -> str:
    """A number as the pages show it with one decimal (toLocaleString): half up on the JSON's decimal text,
    so 18.65 -> "18.7" where Python's f"{18.65:.1f}" gives "18.6"."""
    return str(Decimal(repr(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def report_name() -> str:
    """The committed report only when asked (RAEJ_UPDATE_REPORT=1); otherwise a git-ignored copy."""
    return "ui_test_report.md" if os.environ.get("RAEJ_UPDATE_REPORT") == "1" else "ui_test_report_latest.md"


def _selected(config) -> bool:
    return "e2e" in (config.getoption("-m") or "")


def pytest_collection_modifyitems(config, items):
    here = Path(__file__).parent
    skip = pytest.mark.skip(reason="browser tests: run with -m e2e against a running app")
    for item in items:
        if here in Path(item.fspath).parents:
            item.add_marker(pytest.mark.e2e)
            if not _selected(config):
                item.add_marker(skip)


@pytest.fixture(scope="session")
def base_url() -> str:
    """Overrides pytest-playwright's --base-url: the app under test, from RAEJ_E2E_BASE_URL."""
    return os.environ.get("RAEJ_E2E_BASE_URL") or "http://localhost:8000"


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {**browser_context_args, "viewport": VIEWPORT}


@pytest.fixture(scope="session")
def out_dir() -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    return OUT


@pytest.fixture(autouse=True)
def no_browser_errors(request):
    """Every e2e test that uses the `page` fixture fails on a console error, an uncaught page error, or a
    4xx/5xx response, unless it is marked @pytest.mark.allows_errors (it fakes them on purpose)."""
    if "page" not in request.fixturenames:
        yield
        return
    page = request.getfixturevalue("page")
    problems: list[str] = []
    page.on("console", lambda m: m.type == "error" and problems.append(f"console: {m.text}"))
    page.on("pageerror", lambda e: problems.append(f"pageerror: {e}"))
    page.on("response", lambda r: r.status >= 400 and problems.append(f"HTTP {r.status} {r.request.method} {r.url}"))
    yield
    if not request.node.get_closest_marker("allows_errors"):
        assert problems == [], "browser errors:\n" + "\n".join(problems)


@pytest.fixture
def soft(request):
    """soft(check, expected, actual): record an exact-text comparison without failing the test.
    expected=None records an observation (what the page showed), with no match."""
    def record(check: str, expected, actual, note: str = ""):
        _soft.append({"test": request.node.name, "check": check, "expected": expected, "actual": actual,
                      "match": None if expected is None else expected == actual, "note": note})
    return record


class UI:
    """The page plus what the tests watch: console errors, page errors, /api/translate calls."""

    def __init__(self, page, base_url: str, out_dir: Path, name: str):
        self.page, self.base_url, self.out_dir, self.name = page, base_url, out_dir, name
        self.console_errors: list[str] = []
        self.translate_calls: list[str] = []  # "finished" / "failed", one per /api/translate request
        page.on("console", lambda m: m.type == "error" and self.console_errors.append(m.text))
        page.on("pageerror", lambda e: self.console_errors.append(f"pageerror: {e}"))
        page.on("requestfinished", lambda r: "/api/translate" in r.url and self.translate_calls.append("finished"))
        page.on("requestfailed", lambda r: "/api/translate" in r.url and self.translate_calls.append("failed"))

    def open(self):
        self.page.goto(self.base_url + "/")
        self.page.wait_for_selector("#examples button")

    def shot(self, step: str):
        self.page.screenshot(path=str(self.out_dir / f"{self.name}__{step}.png"), full_page=True)

    def direction(self) -> str:
        return self.page.eval_on_selector('input[name="direction"]:checked', "e => e.value")

    def set_direction(self, value: str):
        label = "English → Yopowi" if value == "en_to_target" else "Yopowi → English"
        self.page.locator("#direction label").filter(has_text=label).click()
        assert self.direction() == value

    def example(self, direction: str, text: str):
        label = "English → Yopowi" if direction == "en_to_target" else "Yopowi → English"
        self.page.get_by_role("button", name=f"{label}: {text}").click()

    def submit(self, confirm: bool = False) -> str:
        """Click Translate and wait: "done" (the request ended and the page is idle) or "warned" (the
        direction guard stopped it). confirm=True clicks "Translate anyway" if the guard shows."""
        before = len(self.translate_calls)
        self.page.click("#go")
        deadline = time.monotonic() + TRANSLATE_TIMEOUT_S
        while time.monotonic() < deadline:
            if len(self.translate_calls) > before and self.page.locator("#busy").is_hidden():
                return "done"
            if self.page.locator("#dir-warning").is_visible():
                if not confirm:
                    return "warned"
                confirm = False
                self.page.click("#dir-confirm")
            self.page.wait_for_timeout(200)
        raise AssertionError(f"no answer from /api/translate within {TRANSLATE_TIMEOUT_S} s")

    def text(self, selector: str) -> str:
        """The element's textContent (not inner_text: CSS upper-cases some headings)."""
        return (self.page.locator(selector).text_content() or "").strip()

    def items(self, selector: str) -> list[str]:
        return [t.strip() for t in self.page.locator(f"{selector} li").all_text_contents()]


@pytest.fixture
def ui(page, base_url, out_dir, request) -> UI:
    page.set_default_timeout(30_000)
    return UI(page, base_url, out_dir, request.node.name)


def pytest_runtest_logreport(report):
    if report.when == "call" or (report.when == "setup" and report.outcome != "passed"):
        outcome = "xfail (known finding)" if hasattr(report, "wasxfail") else report.outcome
        _outcomes[report.nodeid.split("::")[-1]] = outcome


def pytest_sessionfinish(session):
    if not _selected(session.config) or not _outcomes:
        return
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "soft_results.json").write_text(json.dumps(_soft, ensure_ascii=False, indent=1))
    lines = [f"# UI test report ({datetime.now():%Y-%m-%d %H:%M})", "",
             f"App: {os.environ.get('RAEJ_E2E_BASE_URL') or 'http://localhost:8000'}. "
             "HARD = asserted; SOFT = exact model text, recorded only (it can drift across model reloads).", "",
             "## HARD checks", "", "| Test | Result |", "|---|---|"]
    lines += [f"| {name} | {outcome} |" for name, outcome in _outcomes.items()]
    lines += ["", "## SOFT checks", "", "| Test | Check | Match | Expected | Actual | Note |", "|---|---|---|---|---|---|"]
    match = {True: "yes", False: "no", None: "(observation)"}
    lines += [f"| {s['test']} | {s['check']} | {match[s['match']]} | {s['expected'] or ''} | {s['actual']} | {s['note']} |"
              for s in _soft]
    video = sorted(OUT.glob("demo_backup.*"))
    if video:
        lines += ["", "## Demo video", ""] + [f"- {v.name}: {v.stat().st_size / 1e6:.1f} MB" for v in video]
    lines += ["", "Screenshots: `<test>__<step>.png` in this folder (git-ignored)."]
    (OUT / report_name()).write_text("\n".join(lines) + "\n")
