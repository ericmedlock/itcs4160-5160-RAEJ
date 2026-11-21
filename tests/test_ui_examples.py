"""SCRUM-160: the translate page's example sentences must not be copied from the prompt or the test set.

A model that has the sentence in its prompt (a convention or grammar example) just copies it, so the
example shows nothing; the 25 test sentences must never be used as examples. No DB, no network: the
grammar and conventions are parsed from data/conlang and rendered the way the prompt renders them.
"""

import json
import re
from pathlib import Path

from app.ingestion.load_conventions import read_conventions
from app.ingestion.parse_grammar import parse_grammar_source
from app.prompting import render

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "app/web/static/translate.html"
EXAMPLE = re.compile(r'\{\s*en:\s*"([^"]*)",\s*yo:\s*"([^"]*)"\s*\}')


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())


def _examples() -> list[tuple[str, str]]:
    block = re.search(r"const EXAMPLES = \[(.*?)\];", PAGE.read_text(encoding="utf-8"), re.S)
    return EXAMPLE.findall(block.group(1)) if block else []


def _prompt_and_source_text() -> str:
    """Every grammar and convention rule rendered as in the prompt (text and JSON), plus the source grammar."""
    rules = parse_grammar_source(ROOT / "data/conlang/Yopowi.vulgar", "yopowi")
    rules += read_conventions(ROOT / "data/conlang/yopowi_conventions.json")[1]
    table = next((r.doc.get("ipa_to_spelling") for r in rules if r.kind == "orthography"), [])
    parts = [render.render_rule_text(rule, table) for rule in rules]
    parts.append(render.render_grammar(rules, table, fmt="json"))
    parts += [path.read_text(encoding="utf-8") for path in (ROOT / "data/conlang").glob("YopowiGrammar*.html")]
    return _norm(" ".join(parts))


def _test_sentences() -> list[str]:
    gold = json.loads((ROOT / "data/gold_set.json").read_text(encoding="utf-8"))["sentences"][:25]
    return [_norm(s[key]) for s in gold for key in ("en", "yo")]


def test_the_page_has_examples() -> None:
    assert len(_examples()) >= 2


def test_ui_examples_are_not_in_the_prompt_context_or_the_test_set() -> None:
    context, tests = _prompt_and_source_text(), _test_sentences()
    for en, yo in _examples():
        for text in (en, yo):
            assert _norm(text) not in context, f"example {text!r} is in the grammar/conventions"
            assert not any(_norm(text) in sentence or sentence in _norm(text) for sentence in tests), \
                f"example {text!r} overlaps a test sentence"
