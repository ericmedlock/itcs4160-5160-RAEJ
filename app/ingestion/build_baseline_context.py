"""Write the full-context baseline to a file and report its size (SCRUM-94).

The file is exactly what full-context mode sends to the LLM:
``render_full_context(lang, fmt)`` from ``app.prompting.render``, with the
grammar format the prompt builder uses (``PROMPT_GRAMMAR_FORMAT``, default
text; ``app.prompting.builder.grammar_format``). Nothing is re-rendered here,
so the file stays byte-identical to the prompt context.

Usage:
    python -m app.ingestion.build_baseline_context --lang-code yopowi
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import tiktoken

from app.prompting.builder import grammar_format
from app.prompting.render import render_full_context

REPO_ROOT = Path(__file__).resolve().parents[2]
DICTIONARY_HEADER = "\n## Dictionary\n"
ENCODING_NAME = "o200k_base"


@dataclass(frozen=True)
class ContextReport:
    """Size of the baseline context, per part and in total."""

    path: Path
    grammar_format: str  # "text" or "json", as in the full-mode prompt
    characters: int
    lines: int
    tokens: int
    grammar_characters: int
    grammar_lines: int
    grammar_tokens: int
    dictionary_characters: int
    dictionary_lines: int
    dictionary_tokens: int


def _encoding():
    return tiktoken.get_encoding(ENCODING_NAME)


def _content_lines(body: str) -> int:
    """Count non-blank lines (one per rule or lexeme)."""
    return sum(1 for line in body.splitlines() if line.strip())


def default_out_path(lang_code: str) -> Path:
    return REPO_ROOT / "data" / "gold" / lang_code / "baseline_context.txt"


def build_baseline_context(lang_code: str, out_path: Path | None = None) -> ContextReport:
    """Write ``render_full_context(lang_code, grammar_format())`` to ``out_path`` and measure it.

    ``out_path`` defaults to ``data/gold/<lang>/baseline_context.txt``.
    The grammar part is everything before ``\\n## Dictionary\\n``; the
    dictionary part is that header and everything after it. Line counts
    exclude the two section headers. In text format a pronoun or possessive
    table takes several lines, so grammar lines can exceed the rule count.

    Raises ValueError for an invalid PROMPT_GRAMMAR_FORMAT.
    """
    fmt = grammar_format()
    text = render_full_context(lang_code, fmt)

    split_at = text.find(DICTIONARY_HEADER)
    if split_at == -1:
        raise ValueError(f"render_full_context({lang_code!r}) has no '## Dictionary' section")
    grammar_part = text[:split_at]
    dictionary_part = text[split_at:]

    out_path = Path(out_path) if out_path is not None else default_out_path(lang_code)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # write_bytes: no newline translation, so the file matches the prompt exactly.
    out_path.write_bytes(text.encode("utf-8"))

    enc = _encoding()
    return ContextReport(
        path=out_path,
        grammar_format=fmt,
        characters=len(text),
        lines=len(text.splitlines()),
        tokens=len(enc.encode(text)),
        grammar_characters=len(grammar_part),
        grammar_lines=_content_lines(grammar_part.removeprefix("## Grammar\n")),
        grammar_tokens=len(enc.encode(grammar_part)),
        dictionary_characters=len(dictionary_part),
        dictionary_lines=_content_lines(dictionary_part[len(DICTIONARY_HEADER):]),
        dictionary_tokens=len(enc.encode(dictionary_part)),
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--lang-code", required=True, help="lang.code, e.g. yopowi")
    args = parser.parse_args(argv)

    r = build_baseline_context(args.lang_code)
    print(f"Wrote {r.path}")
    print(f"{'part':<12}{'chars':>10}{'lines':>8}{'tokens':>10}")
    print(f"{'grammar':<12}{r.grammar_characters:>10,}{r.grammar_lines:>8,}{r.grammar_tokens:>10,}")
    print(f"{'dictionary':<12}{r.dictionary_characters:>10,}{r.dictionary_lines:>8,}{r.dictionary_tokens:>10,}")
    print(f"{'total':<12}{r.characters:>10,}{r.lines:>8,}{r.tokens:>10,}")
    print(f"(grammar format: {r.grammar_format}; tokens: tiktoken {ENCODING_NAME})")


if __name__ == "__main__":
    main()
