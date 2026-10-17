"""Gold-set evaluation: translate the 25 known sentence pairs in both directions and score against the answers.

Two modes, same model, same settings:
  rag   the app as built: English parser + dictionary lookup + selected grammar rules (TranslationEngine), prompt v1.
  full  the "whole context" baseline: no lookup; every request carries the complete dictionary, an affix table and all
        other grammar rules (English-first index for EN->target, A-Z target dictionary for target->EN), with its own
        prompt (FULL_PROMPT_VERSION): the v1 templates assume per-word lookups that this mode does not have.

The LLM is Ollama's native /api/chat with the settings in evaluation/gold_config.py (--client native, the default),
or the app's configured provider (--client app). Each row is scored, logged to fact_translation under one dim_run,
and written to evaluation/results/<tag>.json with the per-call stats.

Usage: python -m evaluation.gold_eval --mode rag|full --tag <run-name> [--limit N] [--directions en_to_target ...]
       [--no-log] [--client native|app] [--context N]
"""

import argparse
import collections
import hashlib
import datetime as dt
import json
import os
import re
import statistics
import time
from pathlib import Path

from rapidfuzz import fuzz

from langchain_core.prompts import ChatPromptTemplate

from app.controller.translator import PROMPT_VERSION, TEMPLATE_HASH, translate
from app.grammar import Grammar, SqlGrammarSource
from app.llm.ollama_native import ContextOverflowError, ReasoningExhaustedError
from app.registry import LanguageRegistry, resolve_lang_code
from app.scoring import lemma_f1, normalize_for_rt, rt_score
from evaluation.metrics import percentile
from evaluation.validity import yv_rate

HERE = Path(__file__).resolve().parent
GOLD = HERE / "test_sentences" / "gold_sentences.json"
RESULTS = HERE / "results"
DIRECTIONS = ("en_to_target", "target_to_en")
LABELS = {"en_to_target": "EN→YO", "target_to_en": "YO→EN"}
CONTEXT_MODES = {"rag": "rag", "full": "full_context"}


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
    """One line per word, A-Z by spelling, spelling only (no IPA) to keep the whole dictionary inside the context window."""
    lexicon = registry.lexicon
    return "\n".join(f"{lx.spelling} ({lexicon.pos_label(lx.pos_code)}): " + "; ".join(s.gloss for s in lx.senses)
                     for lx in sorted(lexicon.lexemes.values(), key=lambda x: (x.spelling.lower(), x.lexeme_id)))


def english_index(registry: LanguageRegistry) -> str:
    """One line per sense, "meaning: word", sorted by English. Used for English -> target: with the target-first list
    the model could not find common words in a 27K-token prompt (BUILD_LOG, gold-set baseline)."""
    rows = [(s.gloss, lx) for lx in registry.lexicon.lexemes.values() for s in lx.senses]
    rows.sort(key=lambda r: (r[0].lower(), r[1].sense_count, r[1].lexeme_id))
    return "\n".join(f"{gloss}: {lx.spelling}" for gloss, lx in rows)


CONDITIONS = {"#V": "when the stem starts with a vowel", "V#": "when the stem ends with a vowel"}


def affix_table(grammar: Grammar) -> str:
    """One line per affix form or particle, in spelling: "cha- = VERB.PRESENT.1SG (verb, present, 1SG) · prefix, always"."""
    lines = []
    for rule in sorted((r for r in grammar.rules.values() if r.kind in ("affix", "particle")), key=lambda r: r.rule_key):
        meaning = ", ".join(([rule.doc["pos"]] if rule.doc.get("pos") else []) + [str(v) for v in rule.doc.get("features", {}).values()])
        allomorphs = rule.doc.get("allomorphs", [])
        conditional = any(a.get("if") for a in allomorphs)
        for a in allomorphs:
            spelling = grammar.spell(a["ipa"])
            if rule.kind == "particle":
                form, where = spelling, f"separate word, {a['position'].replace('_', ' ')}"
            else:
                form = f"{spelling}-" if a["position"] == "prefix" else f"-{spelling}"
                when = CONDITIONS.get(a.get("if"), f"if {a['if']}") if a.get("if") else ("otherwise" if conditional else "always")
                where = f"{a['position']}, {when}"
            lines.append(f"{form} = {rule.rule_key} ({meaning}) · {where}")
    return "\n".join(lines)


def full_context_grammar(grammar: Grammar) -> str:
    """All grammar rules except affixes and particles, which the affix table already lists."""
    return grammar.render([r for r in grammar.rules.values() if r.kind not in ("affix", "particle")])


# Whole-context prompts (v2). Everything that is the same on every call comes first and the sentence comes last: models
# read a long context better with the question at the end, and Ollama can reuse the cached prefix between calls.
FULL_SYSTEM_TO_TARGET = """You translate English into {lang_name}, a constructed language. You know {lang_name} ONLY from the grammar rules, affix table and English index given here. The index is the complete dictionary, so every {lang_name} word you may use is in it.

How to translate:
1. For each English word, find its line in the English index (sorted A to Z, "English meaning: {lang_name} word"). Use only words from the index, spelled exactly as given. Never invent words.
2. If an English word has several {lang_name} words, use the first one unless the sentence clearly needs another.
3. Find each grammatical meaning you need (tense and person, plural, possessive, comparison, question and so on) in the affix table. Attach prefixes and suffixes directly to the stem with no hyphen or space, picking the form whose condition fits the stem. Particles are separate words.
4. Put the words in the order the grammar rules give.
5. Look each word up at most twice. If it is still missing, keep the English word in [square brackets] and move on; do not search the index again and again.
6. Translate the meaning only; do not add words that are not in the source. Write {lang_name} spelling, never IPA.

Reply with ONLY one JSON object and no other text: {{"translation": "<the {lang_name} sentence>", "notes": "<one short sentence about your choices>"}}"""

FULL_HUMAN_TO_TARGET = """Grammar rules:
{grammar}

Affix table ("form = meaning · where it goes"; "cha-" is a prefix, "-sk" a suffix):
{affixes}

English index (English meaning: {lang_name} word, A to Z):
{dictionary}

Translate this English text into {lang_name}, using the method in your instructions.

English: {source_text}"""

FULL_SYSTEM_TO_ENGLISH = """You translate {lang_name}, a constructed language, into English. You know {lang_name} ONLY from the grammar rules, affix table and dictionary given here. The dictionary is complete, so every stem is in it.

How to translate each {lang_name} word:
1. Look the whole word up in the dictionary (sorted A to Z by {lang_name} spelling). If it is there, use that meaning.
2. If it is not there, check the affix table: remove the longest prefix or suffix that matches the start or end of the word, then look up what is left. A word can carry up to two affixes. Small separate words may be particles from the affix table.
3. Look each word up at most twice. If you still cannot find it, keep it as it is and move on; do not search the dictionary again and again.
Then use the grammar rules to recover tense, person, plural, questions and word order, and write natural English.

Reply with ONLY one JSON object and no other text: {{"translation": "<the English sentence>", "notes": "<one short sentence about your choices>"}}"""

FULL_HUMAN_TO_ENGLISH = """Grammar rules:
{grammar}

Affix table ("form = meaning · where it goes"; "cha-" is a prefix, "-sk" a suffix):
{affixes}

Dictionary ({lang_name} word (part of speech): meanings, A to Z):
{dictionary}

Translate this {lang_name} text into English, using the method in your instructions.

{lang_name}: {source_text}"""

FULL_PROMPT_VERSION = "full-v2"
FULL_PROMPTS = {
    "en_to_target": ChatPromptTemplate.from_messages([("system", FULL_SYSTEM_TO_TARGET), ("human", FULL_HUMAN_TO_TARGET)]),
    "target_to_en": ChatPromptTemplate.from_messages([("system", FULL_SYSTEM_TO_ENGLISH), ("human", FULL_HUMAN_TO_ENGLISH)]),
}
FULL_TEMPLATE_HASH = hashlib.sha1("\n".join([FULL_SYSTEM_TO_TARGET, FULL_HUMAN_TO_TARGET, FULL_SYSTEM_TO_ENGLISH,
                                             FULL_HUMAN_TO_ENGLISH]).encode()).hexdigest()


def full_context_messages(direction: str, source_text: str, lang_name: str, dictionary: str, grammar_text: str, affixes: str):
    if direction not in FULL_PROMPTS:
        raise ValueError(f"unknown direction {direction!r}")
    return FULL_PROMPTS[direction].format_messages(lang_name=lang_name, grammar=grammar_text or "(none)", affixes=affixes or "(none)",
                                                   dictionary=dictionary, source_text=source_text)


def _ms(started: float) -> int:
    return int(round((time.perf_counter() - started) * 1000))


class FullContextTranslator:
    """Baseline: the same LLM and JSON contract, but the whole dictionary, affix table and grammar every time (prompt full-v2)."""

    def __init__(self, llm, registry: LanguageRegistry, grammar: Grammar):
        self.llm, self.registry = llm, registry
        self.dictionaries = {"en_to_target": english_index(registry), "target_to_en": dictionary_text(registry)}
        self.grammar_text, self.affixes = full_context_grammar(grammar), affix_table(grammar)

    def translate(self, text: str, direction: str) -> dict:
        messages = full_context_messages(direction, text, self.registry.name, self.dictionaries[direction], self.grammar_text, self.affixes)
        started = time.perf_counter()
        result = translate(self.llm, messages)
        llm_ms = _ms(started)
        usage = getattr(self.llm, "last_usage", None) or {}
        return {"translation": result.translation, "attempts": result.attempts, "timings": {"llm_ms": llm_ms, "total_ms": llm_ms},
                "tokens_in": usage.get("input_tokens", 0) or 0, "tokens_out": usage.get("output_tokens", 0) or 0}


class RagTranslator:
    """The app as built (TranslationEngine), one direction per call."""

    def __init__(self, engine):
        self.engine, self.llm = engine, engine.llm

    def translate(self, text: str, direction: str) -> dict:
        code = self.engine.registry.code
        src, tgt = ("en", code) if direction == "en_to_target" else (code, "en")
        outcome = self.engine.translate(text, src, tgt)
        return {"translation": outcome.translation, "attempts": outcome.attempts, "timings": outcome.timings,
                "tokens_in": outcome.tokens_in, "tokens_out": outcome.tokens_out}


def status_of(exc: Exception) -> str:
    if isinstance(exc, ContextOverflowError):
        return "CONTEXT_OVERFLOW"
    if isinstance(exc, ReasoningExhaustedError) or isinstance(exc.__cause__, ReasoningExhaustedError):
        return "REASONING_EXHAUSTED"
    return "ERROR"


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
    out["statuses"] = dict(collections.Counter(r["status"] for r in rows))
    return out


def run_gold(translator, pairs: list[dict], registry: LanguageRegistry, grammar: Grammar, progress=None, log=None,
             directions=DIRECTIONS) -> dict:
    """Both directions over all pairs. Errors are recorded (scored 0, with a status), not raised."""
    results = {}
    llm_calls = getattr(getattr(translator, "llm", None), "calls", None)
    for direction in directions:
        source_key, gold_key = ("english", "yopowi") if direction == "en_to_target" else ("yopowi", "english")
        rows = []
        for i, pair in enumerate(pairs, 1):
            row = {"id": pair["id"], "source": pair[source_key], "gold": pair[gold_key]}
            first_call = len(llm_calls) if llm_calls is not None else 0
            try:
                out = translator.translate(pair[source_key], direction)
                row.update(output=out["translation"], attempts=out["attempts"], timings=out["timings"],
                           tokens_in=out["tokens_in"], tokens_out=out["tokens_out"], status="OK")
            except Exception as exc:  # noqa: BLE001 - keep going, report the failure
                row.update(output="", error=f"{type(exc).__name__}: {exc}", status=status_of(exc))
            if llm_calls is not None:
                row["calls"] = llm_calls[first_call:]
            if direction == "en_to_target":
                row.update(target_scores(row["gold"], row["output"]))
                row["yv"] = round(yv_rate(row["output"], registry, grammar), 4) if row["output"] else 0.0
            else:
                row.update(english_scores(row["gold"], row["output"]))
            rows.append(row)
            if log:
                log(direction, row)
            if progress:
                progress(direction, i, len(pairs), row)
        results[direction] = {"summary": _summary(rows, direction), "rows": rows}
    return results


def summary_table(results: dict) -> str:
    head = f"Gold set · mode {results['mode']} · context {results.get('context') or '?'} · {results['model']} · tag {results['tag']}"
    lines = [head, "", "| Direction | Exact | Similarity | Word F1 | YV | LAT p50 · p95 | Prompt tokens (mean) | Errors |", "|---|---|---|---|---|---|---|---|"]
    for d in DIRECTIONS:
        if d not in results:
            continue
        s = results[d]["summary"]
        sim = s.get("char_mean", s.get("fuzzy_mean", 0.0))
        f1 = s.get("word_f1_mean", s.get("f1_mean", 0.0))
        yv = f"{s['yv_mean']:.3f}" if "yv_mean" in s else "–"
        lat = s.get("latency_ms")
        lat_text = f"{lat['p50']} · {lat['p95']} ms" if lat else "–"
        lines.append(f"| {LABELS[d]} | {s['exact']}/{s['n']} = {s['exact_rate']:.0%} | {sim:.3f} | {f1:.3f} | {yv} | {lat_text} | {s['tokens_in_mean']} | {s['errors']} |")
    return "\n".join(lines)


def make_fact_logger(connect, registry: LanguageRegistry, llm, run_id: int, mode: str):
    """fact_translation row per gold row, under the prompt version the mode actually used."""
    from app.analytics import log_translation

    version, template_hash = (PROMPT_VERSION, TEMPLATE_HASH) if mode == "rag" else (FULL_PROMPT_VERSION, FULL_TEMPLATE_HASH)

    def write(direction: str, row: dict) -> None:
        conn = connect()
        try:
            log_translation(
                conn, lang_id=registry.lang_id, provider=getattr(llm, "provider", "ollama"), model=llm.model,
                prompt_version=version, template_hash=template_hash, direction=direction,
                retrieval_enabled=mode == "rag", source_text=row["source"], output_text=row["output"] or None,
                latency_ms=(row.get("timings") or {}).get("total_ms"), tokens_in=row.get("tokens_in"), tokens_out=row.get("tokens_out"),
                run_id=run_id, context_mode=CONTEXT_MODES[mode], item_id=row["id"], reference_text=row["gold"],
                exact_match=row["exact"], similarity=row.get("char", row.get("fuzzy")),
                validity=row.get("yv") if direction == "en_to_target" else None, status=row["status"],
            )
        finally:
            conn.close()

    return write


def native_config(base: dict, model: str | None = None, think: str | None = None,
                  num_ctx: int | None = None, options: dict | None = None) -> dict:
    """A copy of RUN_CONFIG with the given overrides ("true"/"false" think values become booleans for Qwen)."""
    cfg = {**base, "options": {**base["options"], **(options or {})}}
    if model:
        cfg["model"] = model
    if think is not None:
        cfg["think"] = {"true": True, "false": False}.get(think.lower(), think)
    if num_ctx:
        cfg["options"]["num_ctx"] = num_ctx
    return cfg


def parse_options(pairs: list[str] | None) -> dict:
    """["top_k=20", "top_p=0.95"] -> {"top_k": 20, "top_p": 0.95}; non-numbers stay strings."""
    out = {}
    for pair in pairs or []:
        key, value = pair.split("=", 1)
        for cast in (int, float):
            try:
                out[key] = cast(value)
                break
            except ValueError:
                continue
        else:
            out[key] = value
    return out


def main(argv: list[str] | None = None) -> dict:
    from app.analytics import register_run
    from app.controller.router import TranslationEngine
    from app.llm.client import get_llm_client
    from app.llm.embeddings import get_embedder
    from app.llm.ollama_native import OllamaNativeClient
    from app.services.vector_service import DEFAULT_THRESHOLD, PgVectorSearcher
    from db.connection import connect
    from evaluation.gold_config import RUN_CONFIG

    parser = argparse.ArgumentParser(prog="python -m evaluation.gold_eval")
    parser.add_argument("--mode", choices=("rag", "full"), required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--client", choices=("native", "app"), default="native",
                        help="native: Ollama /api/chat with evaluation/gold_config.py (default); app: LLM_PROVIDER's adapter")
    parser.add_argument("--provider", default=os.environ.get("LLM_PROVIDER", "lmstudio"), help="--client app only")
    parser.add_argument("--context", type=int, default=None, help="--client app only: the server's context length, recorded")
    parser.add_argument("--lang-code", default=os.environ.get("RAEJ_LANG_CODE"))
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--directions", nargs="+", choices=DIRECTIONS, default=list(DIRECTIONS))
    parser.add_argument("--model", default=None, help="--client native only: override RUN_CONFIG's model")
    parser.add_argument("--think", default=None, help="--client native only: override RUN_CONFIG's think (true|false|low|medium|high)")
    parser.add_argument("--num-ctx", type=int, default=None, help="--client native only: override options.num_ctx")
    parser.add_argument("--option", action="append", default=None, metavar="KEY=VALUE",
                        help="--client native only: override one Ollama option, e.g. --option top_k=20 (repeatable)")
    parser.add_argument("--no-log", action="store_true", help="do not write fact_translation / dim_run rows")
    args = parser.parse_args(argv)

    started = time.perf_counter()
    conn = connect()
    code = resolve_lang_code(conn, args.lang_code)
    registry = LanguageRegistry.load(conn, code)
    grammar_source = SqlGrammarSource(connect, code)
    grammar = grammar_source.grammar()
    if args.client == "native":
        config = native_config(RUN_CONFIG, args.model, args.think, args.num_ctx, parse_options(args.option))
        llm = OllamaNativeClient(config)
        context, settings = config["options"]["num_ctx"], {k: v for k, v in config.items() if k != "base_url"}
    else:
        llm = get_llm_client(args.provider)
        context, settings = args.context, {"provider": args.provider}
    settings = {**settings, "mode": args.mode, "client": args.client}
    if args.mode == "rag":
        embedder = get_embedder()
        engine = TranslationEngine(registry, llm, PgVectorSearcher(connect, embedder, registry.lang_id), DEFAULT_THRESHOLD, grammar=grammar_source)
        translator = RagTranslator(engine)
        settings["embed_model"] = embedder.model
    else:
        translator = FullContextTranslator(llm, registry, grammar)
        settings["prompt_version"] = FULL_PROMPT_VERSION
    pairs = load_gold()[: args.limit]

    log = None
    if not args.no_log:
        run_id = register_run(conn, tag=args.tag, suite="gold", context_length=context, settings=settings)
        log = make_fact_logger(connect, registry, llm, run_id, args.mode)
    conn.close()

    def progress(direction, i, n, row):
        call = (row.get("calls") or [{}])[-1]
        stats = " ".join(f"{k}={call.get(k)}" for k in ("prompt_tokens", "prompt_eval_count", "eval_count", "done_reason", "thinking_len", "content_len", "parse_ok") if k in call)
        print(f"[{LABELS[direction]} {i}/{n}] {row['source']!r} -> {row['output']!r} | gold {row['gold']!r} | exact {row['exact']} "
              f"| {row['status']} {stats} {row.get('error', '')}", flush=True)

    results = {"tag": args.tag, "mode": args.mode, "context": context, "client": args.client, "settings": settings,
               "provider": getattr(llm, "provider", args.provider), "model": llm.model,
               "started_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "lang": code, "n_pairs": len(pairs)}
    results.update(run_gold(translator, pairs, registry, grammar, progress, log, directions=args.directions))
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
