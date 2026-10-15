"""Gold-set evaluation: translate the 25 known sentence pairs in both directions and score against the answers.

Two modes, same model:
  rag   the app as built: English parser + dictionary lookup + selected grammar rules (TranslationEngine).
  full  the "whole context" baseline: no lookup; every request sends the complete dictionary and grammar.

Usage: python -m evaluation.gold_eval --mode rag|full --tag <run-name> [--context N] [--limit N]
--context only records the server's loaded context length in the results; it does not change the server.
"""

import argparse
import datetime as dt
import json
import os
import re
import statistics
import time
from pathlib import Path

from langchain_core.prompts import ChatPromptTemplate
from rapidfuzz import fuzz

from app.controller.translator import translate
from app.grammar import Grammar, SqlGrammarSource
from app.registry import LanguageRegistry, resolve_lang_code
from app.scoring import lemma_f1, normalize_for_rt, rt_score
from evaluation.metrics import percentile
from evaluation.validity import yv_rate

HERE = Path(__file__).resolve().parent
GOLD = HERE / "test_sentences" / "gold_sentences.json"
RESULTS = HERE / "results"
DIRECTIONS = ("en_to_target", "target_to_en")
LABELS = {"en_to_target": "EN→YO", "target_to_en": "YO→EN"}

FULL_SYSTEM_TO_TARGET = """You translate English into {lang_name}, a constructed language. You know {lang_name} ONLY from the dictionary and grammar given here.

How to translate:
1. Use only {lang_name} words from the dictionary, spelled exactly as given. Never invent words.
2. Apply the grammar rules: follow the word order, attach prefixes and suffixes directly to the word with no hyphen or space (pick the form whose condition fits the stem), and write particles as separate words.
3. Write {lang_name} spelling, never IPA.
4. If an English word is not in the dictionary, keep it in [square brackets].
5. Translate the meaning only; do not add words that are not in the source.

Grammar rules:
{grammar}

Dictionary (English meaning: {lang_name} word), sorted by English; for the same meaning the more specific word comes first:
{dictionary}

Reply with ONLY one JSON object and no other text: {{"translation": "<the {lang_name} sentence>", "notes": "<one short sentence about your choices>"}}"""

FULL_SYSTEM_TO_ENGLISH = """You translate {lang_name}, a constructed language, into English. You know {lang_name} ONLY from the dictionary and grammar given here.

How to translate:
1. Split each {lang_name} word into a dictionary word plus any prefixes and suffixes from the grammar rules.
2. Use the grammar rules to recover tense, person, plural, questions and word order.
3. Write natural English. Keep unknown words as they are.

Grammar rules:
{grammar}

Dictionary ({lang_name} word (part of speech): English meanings):
{dictionary}

Reply with ONLY one JSON object and no other text: {{"translation": "<the English sentence>", "notes": "<one short sentence about your choices>"}}"""

FULL_PROMPTS = {
    "en_to_target": ChatPromptTemplate.from_messages([("system", FULL_SYSTEM_TO_TARGET), ("human", "Translate this English text into {lang_name}.\n\nEnglish: {source_text}")]),
    "target_to_en": ChatPromptTemplate.from_messages([("system", FULL_SYSTEM_TO_ENGLISH), ("human", "Translate this {lang_name} text into English.\n\n{lang_name}: {source_text}")]),
}


def load_gold(path: Path = GOLD) -> list[dict]:
    return json.loads(Path(path).read_text())["pairs"]


def normalize_target(text: str) -> list[str]:
    """Lowercase words; hyphens joined (cha-khipkhe = chakhipkhe); punctuation dropped."""
    return re.findall(r"[^\W\d_]+", (text or "").lower().replace("-", ""))


def target_scores(gold: str, output: str) -> dict:
    a, b = normalize_target(gold), normalize_target(output)
    if not a or not b:
        return {"exact": False, "char": 0.0, "word_f1": 0.0}
    overlap = sum(min(a.count(w), b.count(w)) for w in set(a))
    f1 = 2 * overlap / (len(a) + len(b))
    return {"exact": a == b, "char": round(fuzz.ratio(" ".join(a), " ".join(b)) / 100, 4), "word_f1": round(f1, 4)}


def english_scores(gold: str, output: str) -> dict:
    return {"exact": bool(output) and normalize_for_rt(gold) == normalize_for_rt(output),
            "fuzzy": rt_score(gold, output or ""), "f1": round(lemma_f1(gold, output or ""), 4)}


def dictionary_text(registry: LanguageRegistry) -> str:
    """One line per word, spelling only (no IPA) to keep the whole dictionary inside the context window."""
    lexicon = registry.lexicon
    return "\n".join(f"{lx.spelling} ({lexicon.pos_label(lx.pos_code)}): " + "; ".join(s.gloss for s in lx.senses)
                     for lx in sorted(lexicon.lexemes.values(), key=lambda x: x.lexeme_id))


def english_index(registry: LanguageRegistry) -> str:
    """One line per sense, "meaning: word", sorted by English. Used for English -> target: with the target-first list
    the model could not find common words in a 27K-token prompt (BUILD_LOG, gold-set baseline)."""
    rows = [(s.gloss, lx) for lx in registry.lexicon.lexemes.values() for s in lx.senses]
    rows.sort(key=lambda r: (r[0].lower(), r[1].sense_count, r[1].lexeme_id))
    return "\n".join(f"{gloss}: {lx.spelling}" for gloss, lx in rows)


def full_context_messages(direction: str, source_text: str, lang_name: str, dictionary: str, grammar_text: str):
    if direction not in FULL_PROMPTS:
        raise ValueError(f"unknown direction {direction!r}")
    return FULL_PROMPTS[direction].format_messages(lang_name=lang_name, grammar=grammar_text, dictionary=dictionary, source_text=source_text)


def _ms(started: float) -> int:
    return int(round((time.perf_counter() - started) * 1000))


class FullContextTranslator:
    """Baseline: the same LLM and JSON contract, but the whole dictionary and grammar in every prompt
    (English-first index for English -> target, target-first dictionary for target -> English)."""

    def __init__(self, llm, registry: LanguageRegistry, grammar: Grammar):
        self.llm, self.registry = llm, registry
        self.dictionaries = {"en_to_target": english_index(registry), "target_to_en": dictionary_text(registry)}
        self.grammar_text = grammar.render(list(grammar.rules.values()))

    def translate(self, text: str, direction: str) -> dict:
        messages = full_context_messages(direction, text, self.registry.name, self.dictionaries[direction], self.grammar_text)
        started = time.perf_counter()
        result = translate(self.llm, messages)
        llm_ms = _ms(started)
        usage = getattr(self.llm, "last_usage", None) or {}
        return {"translation": result.translation, "attempts": result.attempts, "timings": {"llm_ms": llm_ms, "total_ms": llm_ms},
                "tokens_in": usage.get("input_tokens", 0) or 0, "tokens_out": usage.get("output_tokens", 0) or 0}


class RagTranslator:
    """The app as built (TranslationEngine), one direction per call."""

    def __init__(self, engine):
        self.engine = engine

    def translate(self, text: str, direction: str) -> dict:
        code = self.engine.registry.code
        src, tgt = ("en", code) if direction == "en_to_target" else (code, "en")
        outcome = self.engine.translate(text, src, tgt)
        return {"translation": outcome.translation, "attempts": outcome.attempts, "timings": outcome.timings,
                "tokens_in": outcome.tokens_in, "tokens_out": outcome.tokens_out}


def _summary(rows: list[dict], direction: str) -> dict:
    n = len(rows)
    out = {"n": n, "exact": sum(r["exact"] for r in rows)}
    out["exact_rate"] = round(out["exact"] / n, 4) if n else 0.0
    keys = ("char", "word_f1", "yv") if direction == "en_to_target" else ("fuzzy", "f1")
    for k in keys:
        out[f"{k}_mean"] = round(statistics.fmean(r.get(k, 0.0) for r in rows), 4) if n else 0.0
    totals = [r["timings"]["total_ms"] for r in rows if r.get("timings")]
    if totals:
        out["latency_ms"] = {"p50": round(percentile(totals, 50)), "p95": round(percentile(totals, 95))}
    tokens = [r["tokens_in"] for r in rows if r.get("tokens_in")]
    out["tokens_in_mean"] = round(statistics.fmean(tokens)) if tokens else 0
    out["errors"] = sum(1 for r in rows if r.get("error"))
    return out


def run_gold(translator, pairs: list[dict], registry: LanguageRegistry, grammar: Grammar, progress=None) -> dict:
    """Both directions over all pairs. Errors are recorded (scored 0), not raised."""
    results = {}
    for direction in DIRECTIONS:
        source_key, gold_key = ("english", "yopowi") if direction == "en_to_target" else ("yopowi", "english")
        rows = []
        for i, pair in enumerate(pairs, 1):
            row = {"id": pair["id"], "source": pair[source_key], "gold": pair[gold_key]}
            try:
                out = translator.translate(pair[source_key], direction)
                row.update(output=out["translation"], attempts=out["attempts"], timings=out["timings"],
                           tokens_in=out["tokens_in"], tokens_out=out["tokens_out"])
            except Exception as exc:  # noqa: BLE001 - keep going, report the failure
                row.update(output="", error=f"{type(exc).__name__}: {exc}")
            if direction == "en_to_target":
                row.update(target_scores(row["gold"], row["output"]))
                row["yv"] = round(yv_rate(row["output"], registry, grammar), 4) if row["output"] else 0.0
            else:
                row.update(english_scores(row["gold"], row["output"]))
            rows.append(row)
            if progress:
                progress(direction, i, len(pairs), row)
        results[direction] = {"summary": _summary(rows, direction), "rows": rows}
    return results


def summary_table(results: dict) -> str:
    head = f"Gold set · mode {results['mode']} · context {results.get('context') or '?'} · {results['model']} · tag {results['tag']}"
    lines = [head, "", "| Direction | Exact | Similarity | Word F1 | YV | LAT p50 · p95 | Prompt tokens (mean) | Errors |", "|---|---|---|---|---|---|---|---|"]
    for d in DIRECTIONS:
        s = results[d]["summary"]
        sim = s.get("char_mean", s.get("fuzzy_mean", 0.0))
        f1 = s.get("word_f1_mean", s.get("f1_mean", 0.0))
        yv = f"{s['yv_mean']:.3f}" if "yv_mean" in s else "–"
        lat = s.get("latency_ms")
        lat_text = f"{lat['p50']} · {lat['p95']} ms" if lat else "–"
        lines.append(f"| {LABELS[d]} | {s['exact']}/{s['n']} = {s['exact_rate']:.0%} | {sim:.3f} | {f1:.3f} | {yv} | {lat_text} | {s['tokens_in_mean']} | {s['errors']} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> dict:
    from app.controller.router import TranslationEngine
    from app.llm.client import get_llm_client
    from app.llm.embeddings import get_embedder
    from app.services.vector_service import DEFAULT_THRESHOLD, PgVectorSearcher
    from db.connection import connect

    parser = argparse.ArgumentParser(prog="python -m evaluation.gold_eval")
    parser.add_argument("--mode", choices=("rag", "full"), required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--provider", default=os.environ.get("LLM_PROVIDER", "lmstudio"))
    parser.add_argument("--lang-code", default=os.environ.get("RAEJ_LANG_CODE"))
    parser.add_argument("--context", type=int, default=None, help="the server's loaded context length, recorded in the results")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args(argv)

    started = time.perf_counter()
    conn = connect()
    code = resolve_lang_code(conn, args.lang_code)
    registry = LanguageRegistry.load(conn, code)
    conn.close()
    grammar_source = SqlGrammarSource(connect, code)
    grammar = grammar_source.grammar()
    llm = get_llm_client(args.provider)
    if args.mode == "rag":
        embedder = get_embedder()
        engine = TranslationEngine(registry, llm, PgVectorSearcher(connect, embedder, registry.lang_id), DEFAULT_THRESHOLD, grammar=grammar_source)
        translator = RagTranslator(engine)
    else:
        translator = FullContextTranslator(llm, registry, grammar)
    pairs = load_gold()[: args.limit]

    def progress(direction, i, n, row):
        print(f"[{LABELS[direction]} {i}/{n}] {row['source']!r} -> {row['output']!r} | gold {row['gold']!r} | exact {row['exact']} {row.get('error', '')}", flush=True)

    results = {"tag": args.tag, "mode": args.mode, "context": args.context, "provider": args.provider, "model": llm.model,
               "started_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "lang": code, "n_pairs": len(pairs)}
    results.update(run_gold(translator, pairs, registry, grammar, progress))
    results["seconds"] = round(time.perf_counter() - started, 1)
    results["summary_table"] = summary_table(results)
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{args.tag}.json"
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False, default=str))
    print(f"\nResults written to {out} ({results['seconds']} s)\n")
    print(results["summary_table"])
    return results


if __name__ == "__main__":
    main()
