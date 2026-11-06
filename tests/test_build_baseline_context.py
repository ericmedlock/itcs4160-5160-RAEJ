"""Tests for app/ingestion/build_baseline_context.py (SCRUM-94). No DB, no network."""

import pytest

from app.ingestion import build_baseline_context as bbc

FAKE_CONTEXT = (
    "## Grammar\n"
    "TYPOLOGY: word order S-V-IO-O\n"
    "AFFIX.PLURAL: otn-/otna- before nouns\n"
    "POSSESSIVE_ORDER: possessor follows the noun\n"
    "\n## Dictionary\n"
    "jald (n): water, rain, shower\n"
    "kojk (n): woman, wife, mother\n"
)


class WordEncoder:
    """Stand-in for tiktoken: one token per whitespace-separated word."""

    def encode(self, text):
        return text.split()


@pytest.fixture
def fake_render(monkeypatch):
    calls = []

    def render(lang):
        calls.append(lang)
        return FAKE_CONTEXT

    monkeypatch.setattr(bbc, "render_full_context", render)
    monkeypatch.setattr(bbc, "_encoding", WordEncoder)
    return calls


def test_writes_rendered_context_byte_identical(fake_render, tmp_path):
    out = tmp_path / "gold" / "yopowi" / "baseline_context.txt"
    report = bbc.build_baseline_context("yopowi", out)

    assert fake_render == ["yopowi"]
    assert report.path == out
    assert out.read_bytes() == FAKE_CONTEXT.encode("utf-8")


def test_counts(fake_render, tmp_path):
    report = bbc.build_baseline_context("yopowi", tmp_path / "ctx.txt")
    grammar, dictionary = FAKE_CONTEXT.split("\n## Dictionary\n")

    assert report.grammar_lines == 3
    assert report.dictionary_lines == 2
    assert report.characters == len(FAKE_CONTEXT)
    assert report.lines == len(FAKE_CONTEXT.splitlines())
    assert report.grammar_characters == len(grammar)
    assert report.dictionary_characters == len(FAKE_CONTEXT) - len(grammar)
    assert report.grammar_characters + report.dictionary_characters == report.characters
    assert report.grammar_tokens == len(grammar.split())
    assert report.dictionary_tokens == len(("## Dictionary\n" + dictionary).split())
    assert report.tokens == len(FAKE_CONTEXT.split())


def test_rerun_gives_identical_file(fake_render, tmp_path):
    out = tmp_path / "ctx.txt"
    first = bbc.build_baseline_context("yopowi", out)
    first_bytes = out.read_bytes()
    second = bbc.build_baseline_context("yopowi", out)

    assert out.read_bytes() == first_bytes
    assert first == second


def test_default_path_is_data_gold_lang(fake_render, monkeypatch, tmp_path):
    monkeypatch.setattr(bbc, "REPO_ROOT", tmp_path)
    report = bbc.build_baseline_context("yopowi")

    assert report.path == tmp_path / "data" / "gold" / "yopowi" / "baseline_context.txt"
    assert report.path.read_bytes() == FAKE_CONTEXT.encode("utf-8")


def test_missing_dictionary_section_raises(monkeypatch, tmp_path):
    monkeypatch.setattr(bbc, "render_full_context", lambda lang: "## Grammar\nrule\n")
    monkeypatch.setattr(bbc, "_encoding", WordEncoder)
    with pytest.raises(ValueError):
        bbc.build_baseline_context("yopowi", tmp_path / "ctx.txt")
