"""
SCRUM-113: evaluate the RAG translator on the gold set, per prompt version (and model).
SCRUM-127: --modes full,rag also runs the full-context baseline (the whole
dictionary and grammar in every prompt) and compares the two.

    python -m evaluation.run_eval --prompts v1,v2 --runs 3 [--models lmstudio,ollama=gpt-oss:20b]

Every sentence goes through app.controller.router.route(), which writes one
fact_translation row per call. Cost and speed (latency, tokens, OOV) are
then aggregated from those rows in SQL; quality metrics compare each output
with the gold `yo` string in Python. Results go to evaluation/results/:
<tag>.md (table + analysis), <tag>.csv, <tag>.json (run metadata and every
output) and <tag>_*.svg charts.

Settings come from .env, as for the app: LLM_PROVIDER / LLM_MODEL /
LLM_TEMPERATURE, PROMPT_GRAMMAR_FORMAT, SIMILARITY_THRESHOLD. Evaluation
runs use LLM_TEMPERATURE=0 for gpt-oss-20b (0.6 for Qwen 3 thinking mode).
--models takes providers, optionally with a model id: `lmstudio` uses
LLM_MODEL, `ollama=gpt-oss:20b` overrides it. LLM_BASE_URL, if set,
applies to every provider, so leave it unset to compare providers in one run.

Round trip (E3) is skipped: it needs Yopowi -> English (SCRUM-112, Sprint 4).
"""

from __future__ import annotations

import argparse
import json
import os
import time
from collections import Counter
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html import escape
from pathlib import Path

from dotenv import load_dotenv

from app.llm.base import LLMClient, LLMError
from app.models.schemas import TranslationRequest
from evaluation import chrf, metrics

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GOLD = REPO_ROOT / "data" / "gold_set.json"
DEFAULT_PROBES = REPO_ROOT / "evaluation" / "test_sentences" / "oov_probes.json"
DEFAULT_OUT = REPO_ROOT / "evaluation" / "results"
DEFAULT_LIMIT = 25
LANG = "yopowi"
ROUND_TRIP_NOTE = "skipped: needs Yopowi -> English (SCRUM-112, Sprint 4)"
# A failure on the first call that means nothing else will work either.
FATAL_CODES = {"config_error", "retrieval_unavailable", "llm_unavailable", "llm_rejected"}

FACT_STATS_SQL = """
SELECT m.provider, m.model_name, p.version, p.template_hash, f.retrieval_enabled,
       count(*) AS n,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY f.latency_ms) AS latency_p50,
       percentile_cont(0.95) WITHIN GROUP (ORDER BY f.latency_ms) AS latency_p95,
       avg(f.tokens_in) AS tokens_in_mean,
       avg(f.tokens_out) AS tokens_out_mean,
       sum(f.tokens_in) AS tokens_in_total,
       sum(f.tokens_out) AS tokens_out_total,
       sum(f.oov_count) AS oov_total
FROM fact_translation AS f
JOIN dim_model AS m ON m.model_id = f.model_id
JOIN dim_prompt AS p ON p.prompt_id = f.prompt_id
JOIN lang AS l ON l.lang_id = f.lang_id
WHERE f.translation_id > %s AND f.translation_id <= %s
  AND l.code = %s AND f.source_text = ANY(%s)
GROUP BY m.provider, m.model_name, p.version, p.template_hash, f.retrieval_enabled
"""
MODES = ("rag", "full")
PROMPT_CACHE = ("on", "off", "unknown")
# A server that reports far fewer prompt tokens than were sent cut the prompt off
# (context length too small). o200k is the estimate; a model's own tokenizer differs a little.
TRUNCATION_RATIO = 0.75
MAX_ID_SQL = "SELECT coalesce(max(translation_id), 0) FROM fact_translation"
TABLES_SQL = "SELECT to_regclass('fact_translation'), to_regclass('dim_model'), to_regclass('dim_prompt')"
VERBS_SQL = """
SELECT x.spelling FROM lexeme AS x JOIN lang AS l ON l.lang_id = x.lang_id
WHERE l.code = %s AND x.pos_code = 'v'
"""


class RecordingLLM(LLMClient):
    """Wraps the real client and keeps every raw reply, so first-reply JSON validity can be scored."""

    def __init__(self, inner: LLMClient):
        self.inner = inner
        self.provider = inner.provider
        self.model = inner.model
        self.temperature = getattr(inner, "temperature", None)
        self.replies: list[str | None] = []
        self.reported_model: str | None = None
        self.prompt_tokens_estimate: int | None = None  # o200k count of the first prompt sent (SCRUM-127)
        self.tokens_in_reported: int | None = None  # what the server says it read, first reply

    def generate(self, messages):
        if self.prompt_tokens_estimate is None:
            self.prompt_tokens_estimate = _estimate_tokens(messages)
        try:
            reply = self.inner.generate(messages)
        except LLMError:
            self.replies.append(None)
            raise
        self.replies.append(reply.text)
        self.reported_model = reply.model
        if self.tokens_in_reported is None:
            self.tokens_in_reported = reply.tokens_in
        return reply


def _encoding():
    import tiktoken

    return tiktoken.get_encoding("o200k_base")


def _estimate_tokens(messages) -> int:
    enc = _encoding()
    return sum(len(enc.encode(str(m.content))) for m in messages)


class Backend:
    """The real pipeline and database. Tests replace it with a fake."""

    def make_llm(self, provider: str, model: str | None) -> LLMClient:
        from app.llm.client import get_llm_client

        with _env(LLM_MODEL=model):
            return get_llm_client(provider)

    def translate(self, text: str, prompt_version: str, llm: LLMClient, mode: str = "rag"):
        from app.controller.router import route

        return route(TranslationRequest(source_text=text, source_lang="en", target_lang=LANG),
                     prompt_version=prompt_version, mode=mode, llm=llm)

    def template_hash(self, prompt_version: str) -> str:
        from app.prompting.builder import template_hash

        return template_hash(prompt_version)

    def grammar_format(self) -> str:
        from app.prompting.builder import grammar_format

        return grammar_format()

    def check_tables(self) -> None:
        from app import db

        with closing(db.connect()) as conn, conn, conn.cursor() as cur:
            cur.execute(TABLES_SQL)
            if None in cur.fetchone():
                raise SystemExit("Analytics tables are missing: run `python db/init_db.py` first.")

    def max_translation_id(self) -> int:
        from app import db

        return db.fetch_all(MAX_ID_SQL)[0][0]

    def fact_stats(self, start_id: int, end_id: int, lang: str, sources: list[str]) -> list[dict]:
        from app import db

        names = ["provider", "model_name", "version", "template_hash", "retrieval_enabled", "n",
                 "latency_p50", "latency_p95",
                 "tokens_in_mean", "tokens_out_mean", "tokens_in_total", "tokens_out_total", "oov_total"]
        rows = db.fetch_all(FACT_STATS_SQL, (start_id, end_id, lang, sources))
        return [dict(zip(names, row)) for row in rows]

    def vocabulary(self, lang: str) -> tuple[metrics.Vocabulary, set[str]]:
        from app import db
        from app.prompting.render import apply_orthography
        from app.services import dictionary_service, grammar_service

        rules = grammar_service.get_all_rules(lang)
        table = next((r.doc.get("ipa_to_spelling") for r in rules if r.kind == "orthography"), None) or []
        spell = lambda ipa: apply_orthography(ipa, table)  # noqa: E731
        words = {part for x in dictionary_service.get_all_lexemes(lang) for part in x.spelling.split()}
        prefixes, suffixes = set(), set()
        for rule in rules:
            if rule.kind in ("affix", "particle"):
                for form in rule.doc.get("allomorphs", []):
                    target = {"prefix": prefixes, "suffix": suffixes}.get(form.get("position"), words)
                    target.add(spell(form["ipa"]))
            elif rule.kind in ("pronoun_set", "possessive_set"):
                words |= {spell(ipa) for ipa in _leaves(rule.doc)}
        verbs = {metrics.normalize(row[0]) for row in db.fetch_all(VERBS_SQL, (lang,))}
        return metrics.Vocabulary(words, prefixes, suffixes), verbs

    def recall(self, lang: str, probes: list[dict], k: int = 5) -> dict:
        """Recall@1 and Recall@k of vector search (configured SIMILARITY_THRESHOLD) on synonym probes."""
        from app import db
        from app.services.dictionary_service import lookup_by_gloss
        from app.services.vector_service import semantic_search

        rows = []
        with closing(db.connect()) as conn:
            for probe in probes:
                with conn:
                    expected = {x.lexeme_id for x, _ in lookup_by_gloss(probe["expected"], lang=lang, conn=conn)}
                    hits = semantic_search(probe["probe"], lang=lang, conn=conn, top_k=k)
                rank = next((i for i, h in enumerate(hits, 1) if h.lexeme_id in expected), None)
                rows.append({"probe": probe["probe"], "expected": probe["expected"], "rank": rank,
                             "top": [h.spelling for h in hits]})
        n = len(rows)
        return {"k": k, "n": n, "recall_at_1": sum(r["rank"] == 1 for r in rows) / n if n else None,
                "recall_at_k": sum(r["rank"] is not None for r in rows) / n if n else None, "rows": rows}


def _leaves(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _leaves(item)


@contextmanager
def _env(**values):
    """Set env vars (None = leave as is) for the duration of the block."""
    old = {k: os.environ.get(k) for k in values}
    os.environ.update({k: v for k, v in values.items() if v is not None})
    try:
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


@dataclass
class Call:
    """One sentence, one run."""

    id: str
    en: str
    gold: str
    run: int
    output: str | None
    fallback_code: str | None
    latency_ms: int | None
    json_first_try: bool
    word_f1: float
    exact: bool
    ipa: bool
    unk: int
    valid_words: int
    total_words: int
    person_missing: int
    person_marked: int
    unknown_words: list[str] = field(default_factory=list)
    chrf: float | None = None  # SCRUM-157
    order_only: bool | None = None  # SCRUM-158
    prompt_tokens_estimate: int | None = None  # SCRUM-127: o200k count of the prompt sent
    tokens_in_reported: int | None = None  # SCRUM-127: prompt tokens the server reported


def load_gold(path: Path, limit: int = DEFAULT_LIMIT) -> list[dict]:
    sentences = json.loads(Path(path).read_text(encoding="utf-8"))["sentences"][:limit]
    if not sentences:
        raise SystemExit(f"No sentences in {path}")
    return sentences


def parse_models(value: str | None) -> list[tuple[str, str | None]]:
    """`lmstudio,ollama=gpt-oss:20b` -> [("lmstudio", None), ("ollama", "gpt-oss:20b")]."""
    items = [v.strip() for v in (value or os.environ.get("LLM_PROVIDER") or "lmstudio").split(",") if v.strip()]
    return [(p.strip(), m.strip() or None) if "=" in item else (item, None)
            for item in items for p, _, m in [item.partition("=")]]


def score_call(sentence: dict, run: int, result, llm: RecordingLLM, vocab: metrics.Vocabulary,
               verbs: set[str]) -> Call:
    from app.controller.translator import parse_reply

    output = None if result.is_fallback else result.translated_text
    first = llm.replies[0] if llm.replies else None
    valid, total = vocab.validity(output)
    missing, marked = metrics.missing_person_prefix(output, sentence.get("words", []), verbs)
    return Call(
        id=sentence["id"], en=sentence["en"], gold=sentence["yo"], run=run, output=output,
        fallback_code=result.fallback_code, latency_ms=result.latency_ms,
        json_first_try=first is not None and parse_reply(first) is not None,
        word_f1=metrics.word_f1(output, sentence["yo"]), exact=metrics.exact_match(output, sentence["yo"]),
        ipa=metrics.has_ipa(output), unk=metrics.unk_count(output), valid_words=valid, total_words=total,
        person_missing=missing, person_marked=marked, unknown_words=list(result.unknown_words),
        chrf=chrf.sentence(output, sentence["yo"]), order_only=metrics.order_only_match(output, sentence["yo"]),
        prompt_tokens_estimate=llm.prompt_tokens_estimate, tokens_in_reported=llm.tokens_in_reported,
    )


def truncated(call: Call) -> bool:
    """The server reported far fewer prompt tokens than were sent: the prompt was cut off."""
    est, got = call.prompt_tokens_estimate, call.tokens_in_reported
    return bool(est and got is not None and got < TRUNCATION_RATIO * est)


def summarize(calls: list[Call], fact: dict | None) -> dict:
    """Every metric for one (model, prompt version) group, in report order (word F1 first)."""
    n = len(calls)
    by_sentence: dict[str, list] = {}
    for c in calls:
        by_sentence.setdefault(c.id, []).append(c.output)
    identical, similarity = metrics.consistency(list(by_sentence.values()))
    valid = sum(c.valid_words for c in calls)
    total = sum(c.total_words for c in calls)
    marked = sum(c.person_marked for c in calls)
    fact = fact or {}
    return {
        "word_f1": metrics.mean(c.word_f1 for c in calls),
        "exact_match": sum(c.exact for c in calls) / n,
        "missing_person_prefix": sum(c.person_missing for c in calls) / marked if marked else None,
        "missing_person_prefix_count": sum(c.person_missing for c in calls),
        "ipa_in_output": sum(c.ipa for c in calls) / n,
        "word_validity": valid / total if total else None,
        "json_first_try": sum(c.json_first_try for c in calls) / n,
        "consistency_identical": identical,
        "consistency_similarity": similarity,
        "latency_p50_ms": fact.get("latency_p50"),
        "latency_p95_ms": fact.get("latency_p95"),
        "tokens_in_mean": fact.get("tokens_in_mean"),
        "tokens_out_mean": fact.get("tokens_out_mean"),
        "tokens_in_total": fact.get("tokens_in_total"),
        "tokens_out_total": fact.get("tokens_out_total"),
        "oov_count": fact.get("oov_total"),
        "unk_markers": sum(c.unk for c in calls),
        "fallbacks": sum(c.output is None for c in calls),
        # Translated = a non-fallback, non-empty output; fallback_codes says why the others failed.
        "translated": sum(bool(c.output and c.output.strip()) for c in calls),
        "fallback_codes": dict(Counter(c.fallback_code for c in calls if c.fallback_code)),
        "calls": n,
        "fact_rows": fact.get("n", 0),
        **chrf.summary([(c.run, c.output, c.gold) for c in calls]),
        **metrics.order_only_summary([(c.id, c.order_only) for c in calls]),
        "prompt_tokens_estimate_mean": metrics.mean(c.prompt_tokens_estimate for c in calls),
        "tokens_in_reported_mean": metrics.mean(c.tokens_in_reported for c in calls),
        "possibly_truncated": sum(truncated(c) for c in calls),
    }


METRIC_LABELS = [
    ("word_f1", "Word F1 (mean)", "f3"),
    ("exact_match", "Exact match", "pct"),
    ("missing_person_prefix", "Missing person prefix (share of person-marked verbs)", "pct"),
    ("ipa_in_output", "IPA in output", "pct"),
    ("word_validity", "Word validity (output words in dictionary)", "pct"),
    ("json_first_try", "JSON valid on first reply", "pct"),
    ("consistency_identical", "Consistency: identical across runs", "pct"),
    ("consistency_similarity", "Consistency: mean pairwise similarity", "f3"),
    ("recall_at_1", "Recall@1 (synonym probes)", "pct"),
    ("recall_at_5", "Recall@5 (synonym probes)", "pct"),
    ("latency_p50_ms", "Latency median (ms)", "int"),
    ("latency_p95_ms", "Latency p95 (ms)", "int"),
    ("tokens_in_mean", "Tokens in (mean)", "int"),
    ("tokens_out_mean", "Tokens out (mean)", "int"),
    ("oov_count", "OOV words (retrieval misses)", "int"),
    ("unk_markers", "[UNK:...] in outputs", "int"),
    ("fallbacks", "Fallback results", "int"),
    ("round_trip", "Round trip", "text"),
]
CHRF_COLUMNS = ["chrf_mean", "chrf_min", "chrf_max"]  # SCRUM-157, after the existing CSV columns
ORDER_ONLY_COLUMNS = ["order_only_count", "order_only_rate", "order_only_sentences"]  # SCRUM-158, after chrF
# SCRUM-127, after the order-only columns
MODE_COLUMNS = ["mode", "prompt_cache", "prompt_tokens_estimate_mean", "tokens_in_reported_mean",
                "possibly_truncated"]
SENTENCE_COLUMNS = ["id", "run", "provider", "model", "prompt_version", "output", "gold", "word_f1", "exact",
                    "order_only", "chrf", "mode"]


def fmt(value, kind: str) -> str:
    if value is None:
        return "n/a"
    if kind == "pct":
        return f"{value:.1%}"
    if kind == "f3":
        return f"{value:.3f}"
    if kind == "f2":
        return f"{value:.2f}"
    if kind == "int":
        return f"{round(float(value)):,}"
    return str(value)


def evaluate(*, prompts: list[str], runs: int, models: list[tuple[str, str | None]], gold_path: Path,
             probes_path: Path | None, out_dir: Path, tag: str | None = None, limit: int = DEFAULT_LIMIT,
             backend: Backend | None = None, log=print, modes: list[str] = ("rag",),
             prompt_cache: str = "unknown") -> dict:
    """Run the evaluation and write the reports. Returns the results dict (also saved as <tag>.json)."""
    backend = backend or Backend()
    sentences = load_gold(gold_path, limit)
    grammar_fmt = backend.grammar_format()
    backend.check_tables()
    vocab, verbs = backend.vocabulary(LANG)
    gold_valid, gold_total = map(sum, zip(*(vocab.validity(s["yo"]) for s in sentences)))

    started = datetime.now(timezone.utc)
    start_id = backend.max_translation_id()
    groups, meta_models = [], []
    for provider, model in models:
        base = backend.make_llm(provider, model)
        temperature = getattr(base, "temperature", None)
        if temperature is None:
            log(f"warning: LLM_TEMPERATURE is not set for {provider}; the server default is used (recorded).")
        model_info = {"provider": provider, "model": base.model, "temperature": temperature}
        meta_models.append(model_info)
        for mode, version in [(m, v) for m in modes for v in prompts]:
            calls: list[Call] = []
            reported = None
            for run in range(1, runs + 1):
                for i, sentence in enumerate(sentences, 1):
                    llm = RecordingLLM(base)
                    result = backend.translate(sentence["en"], version, llm, mode=mode)
                    if not calls and result.is_fallback and result.fallback_code in FATAL_CODES:
                        raise SystemExit(f"First call failed for {provider} {model or base.model} {mode} "
                                         f"({result.fallback_code}): {result.fallback_reason}")
                    reported = llm.reported_model or reported
                    calls.append(score_call(sentence, run, result, llm, vocab, verbs))
                    c = calls[-1]
                    if truncated(c):
                        log(f"warning: {mode} prompt was about {c.prompt_tokens_estimate} tokens but the server "
                            f"read {c.tokens_in_reported}: the model's context length is too small.")
                    log(f"[{provider} {mode} {version} run {run}/{runs} {i}/{len(sentences)}] {sentence['id']} "
                        f"F1 {c.word_f1:.2f} {c.output or c.fallback_code!r}")
            groups.append({"provider": provider, "model": reported or base.model, "temperature": temperature,
                           "mode": mode, "prompt_version": version,
                           "template_hash": backend.template_hash(version), "calls": calls})
    end_id = backend.max_translation_id()

    fact_rows = backend.fact_stats(start_id, end_id, LANG, sorted({s["en"] for s in sentences}))
    recall = _recall(backend, probes_path, log)
    for g in groups:
        fact = next((r for r in fact_rows if (r["provider"], r["model_name"], r["version"], r["template_hash"],
                                               r.get("retrieval_enabled", True))
                     == (g["provider"], g["model"], g["prompt_version"], g["template_hash"],
                         g["mode"] == "rag")), None)
        g["summary"] = summarize(g["calls"], fact)
        rag = g["mode"] == "rag"  # full mode does no retrieval, so recall@k does not apply (n/a)
        g["summary"]["recall_at_1"] = recall.get("recall_at_1") if rag else None
        g["summary"]["recall_at_5"] = recall.get("recall_at_k") if rag else None
        g["summary"]["round_trip"] = ROUND_TRIP_NOTE

    tag = tag or "eval_" + started.strftime("%Y%m%d_%H%M%S")
    results = {
        "tag": tag,
        "story": "SCRUM-113",
        "started_at": started.isoformat(timespec="seconds"),
        "lang": LANG,
        "gold_set": str(Path(gold_path).relative_to(REPO_ROOT)) if Path(gold_path).is_relative_to(REPO_ROOT)
        else str(gold_path),
        "sentences": len(sentences),
        "runs": runs,
        "prompt_versions": prompts,
        "modes": list(modes),
        "prompt_cache": prompt_cache,
        "grammar_format": grammar_fmt,
        "models": meta_models,
        "similarity_threshold": os.environ.get("SIMILARITY_THRESHOLD"),
        "fact_translation_ids": [start_id + 1, end_id],
        "gold_word_validity": gold_valid / gold_total if gold_total else None,
        "round_trip": ROUND_TRIP_NOTE,
        "recall": recall,
        "groups": [{**{k: v for k, v in g.items() if k != "calls"},
                    "calls": [c.__dict__ for c in g["calls"]]} for g in groups],
    }
    write_reports(results, Path(out_dir))
    return results


def _recall(backend: Backend, probes_path: Path | None, log) -> dict:
    if not probes_path or not Path(probes_path).exists():
        log(f"Recall@k skipped: no probe file at {probes_path}")
        return {"skipped": f"no probe file ({probes_path})"}
    probes = json.loads(Path(probes_path).read_text(encoding="utf-8"))["probes"]
    try:
        return backend.recall(LANG, probes)
    except Exception as exc:  # embedding server or setting missing: report it, keep the other results
        log(f"Recall@k failed: {type(exc).__name__}: {exc}")
        return {"skipped": f"{type(exc).__name__}: {exc}"}


def _group_label(g: dict, many_models: bool, many_modes: bool = False) -> str:
    label = f"{g['mode']} · {g['prompt_version']}" if many_modes else g["prompt_version"]
    return f"{g['provider']} {g['model']} · {label}" if many_models else label


def write_reports(results: dict, out_dir: Path) -> None:
    # Results saved before SCRUM-127 (e.g. rescored by rescore_chrf) have no modes: they were all RAG.
    results.setdefault("modes", ["rag"])
    results.setdefault("prompt_cache", "unknown")
    for g in results["groups"]:
        g.setdefault("mode", "rag")
    out_dir.mkdir(parents=True, exist_ok=True)
    tag, groups = results["tag"], results["groups"]
    many = len({(g["provider"], g["model"]) for g in groups}) > 1
    many_modes = len({g["mode"] for g in groups}) > 1
    labels = [_group_label(g, many, many_modes) for g in groups]

    (out_dir / f"{tag}.json").write_text(json.dumps(results, indent=1, ensure_ascii=False, default=str),
                                         encoding="utf-8")

    with open(out_dir / f"{tag}.csv", "w", encoding="utf-8", newline="") as f:
        import csv

        w = csv.writer(f)
        w.writerow(["provider", "model", "temperature", "grammar_format", "prompt_version", "template_hash",
                    *[key for key, _, _ in METRIC_LABELS], *CHRF_COLUMNS,
                    *ORDER_ONLY_COLUMNS, *MODE_COLUMNS])
        for g in groups:
            extra = {"mode": g["mode"], "prompt_cache": results["prompt_cache"], **g["summary"]}
            w.writerow([g["provider"], g["model"], _temp(g["temperature"]), results["grammar_format"],
                        g["prompt_version"], g["template_hash"], *[g["summary"].get(k) for k, _, _ in METRIC_LABELS],
                        *[g["summary"].get(k) for k in CHRF_COLUMNS + ORDER_ONLY_COLUMNS],
                        *[extra.get(k) for k in MODE_COLUMNS]])

    with open(out_dir / f"{tag}_sentences.csv", "w", encoding="utf-8", newline="") as f:  # SCRUM-157
        import csv

        w = csv.writer(f)
        w.writerow(SENTENCE_COLUMNS)
        w.writerows([{**g, **c}.get(k) for k in SENTENCE_COLUMNS] for g in groups for c in g["calls"])

    charts = [_bar_chart(out_dir / f"{tag}_word_f1.svg", "Word F1 (mean)", labels,
                         [[g["summary"]["word_f1"] or 0 for g in groups]], ["word F1"], 1.0),
              _bar_chart(out_dir / f"{tag}_latency.svg", "Latency (ms)", labels,
                         [[float(g["summary"]["latency_p50_ms"] or 0) for g in groups],
                          [float(g["summary"]["latency_p95_ms"] or 0) for g in groups]], ["median", "p95"], None)]
    (out_dir / f"{tag}.md").write_text(markdown(results, labels, [c.name for c in charts]), encoding="utf-8")


def _temp(t) -> str:
    return "server default" if t is None else f"{t:g}"


def markdown(results: dict, labels: list[str], chart_files: list[str]) -> str:
    groups = results["groups"]
    models = "; ".join(f"{m['provider']} `{m['model']}` (temperature {_temp(m['temperature'])})"
                       for m in results["models"])
    title = "Full-context vs. RAG evaluation" if "full" in results["modes"] else "RAG translator evaluation"
    lines = [
        f"# {title} · {results['tag']}",
        "",
        f"- Story: {'SCRUM-113, SCRUM-127' if 'full' in results['modes'] else 'SCRUM-113'} · started {results['started_at']} · lang `{results['lang']}`",
        f"- Gold set: `{results['gold_set']}`, {results['sentences']} sentences × {results['runs']} run(s)",
        f"- Model(s): {models}",
        f"- Grammar format: `{results['grammar_format']}` · prompt versions: "
        + ", ".join(f"`{g['prompt_version']}` (template_hash `{g['template_hash'][:12]}`)" for g in groups),
        f"- SIMILARITY_THRESHOLD: {results['similarity_threshold'] or 'unset'} · fact_translation ids "
        f"{results['fact_translation_ids'][0]}–{results['fact_translation_ids'][1]}",
        f"- Modes: {', '.join(f'`{m}`' for m in results['modes'])} · prompt caching: {results['prompt_cache']} "
        "(as configured on the server; recorded, not measured)",
        *_truncation_warnings(groups),
        "",
        "## Results",
        "",
        "| Metric | " + " | ".join(labels) + " |",
        "|---|" + "---|" * len(labels),
    ]
    for key, label, kind in METRIC_LABELS:
        lines.append(f"| {label} | " + " | ".join(fmt(g["summary"].get(key), kind) for g in groups) + " |")
        if key == "exact_match":
            lines.append(chrf.table_row(groups, results["sentences"], len(results["models"])))
            lines.append("| Correct words, order differs (not a validity judgement), preliminary | " + " | ".join(
                f"{g['summary']['order_only_count']} / {len(g['calls'])} ({g['summary']['order_only_sentences']} "
                f"of {results['sentences']} sentences)" for g in groups) + " |")
    lines += [
        "",
        "Word F1: F1 over normalized word multisets (lowercase, `.,?!` stripped) vs. gold `yo`, mean over "
        "all sentences and runs. Missing person prefix: the gold verb carries a VERB.PRESENT/PAST prefix and "
        "the output has the bare dictionary stem instead. Word validity counts a word as valid if it is a "
        "dictionary word, possibly with known affixes; the gold sentences themselves score "
        f"{fmt(results['gold_word_validity'], 'pct')}. Latency, tokens and OOV come from the fact_translation "
        "rows (SQL); a fallback before the LLM call writes no row. Recall@k uses the configured "
        "SIMILARITY_THRESHOLD and is the same for every prompt version.",
        "",
        *[f"![{f}]({f})" for f in chart_files],
        "",
        *_mode_comparison(groups),
        "## Comparison of prompt strategies",
        "",
        *_comparison(groups),
        "",
        "## Where each prompt failed (lowest word F1, run 1)",
        "",
    ]
    for g, label in zip(groups, labels):
        worst = sorted((c for c in g["calls"] if c["run"] == 1), key=lambda c: c["word_f1"])[:3]
        lines.append(f"**{label}**")
        lines.append("")
        lines += [f"- {c['id']} (F1 {c['word_f1']:.2f}): \"{c['en']}\" → `{c['output'] or c['fallback_code']}` "
                  f"(gold `{c['gold']}`)" for c in worst]
        lines.append("")
    lines += [
        "## Limitations",
        "",
        f"- {results['sentences']} gold sentences, English → Yopowi only; round trip {ROUND_TRIP_NOTE}.",
        "- Word F1 compares surface words, so a correct synonym or a different but valid word order scores lower.",
        "- Word validity accepts any known affix on any dictionary word, so it catches invented words, "
        "not wrong inflections.",
        "- Recall@k probes are a draft list (team review required) and measure retrieval only.",
        "- Latency depends on the machine and server load at run time.",
        "",
        "_Add the team's analysis (what worked, notable failures) above before attaching to the sprint report._",
        "",
    ]
    return "\n".join(lines)


def _truncation_warnings(groups: list[dict]) -> list[str]:
    """Header lines for groups where the server read far fewer prompt tokens than were sent."""
    return [f"- **Warning:** {g['mode']} {g['prompt_version']}: {g['summary']['possibly_truncated']} of "
            f"{len(g['calls'])} prompts were cut off (sent about {fmt(g['summary']['prompt_tokens_estimate_mean'], 'int')} "
            f"tokens, the server read {fmt(g['summary']['tokens_in_reported_mean'], 'int')}). Load the model with a "
            "longer context; these results are not valid." for g in groups if g["summary"].get("possibly_truncated")]


MODE_ROWS = [("word_f1", "Word F1 (mean)", "f3", False), ("exact_match", "Exact match", "pct", False),
             ("chrf_mean", "chrF++ (mean across runs)", "f2", False),
             ("latency_p50_ms", "Latency median (ms)", "int", True), ("latency_p95_ms", "Latency p95 (ms)", "int", True),
             ("tokens_in_mean", "Tokens in (mean)", "int", True), ("tokens_out_mean", "Tokens out (mean)", "int", True)]


def _mode_comparison(groups: list[dict]) -> list[str]:
    """SCRUM-127: full context vs. RAG side by side, per model and prompt version, with full / RAG ratios."""
    pairs: dict[tuple, dict] = {}
    for g in groups:
        pairs.setdefault((g["provider"], g["model"], g["prompt_version"]), {})[g["mode"]] = g
    out = []
    for (provider, model, version), by_mode in pairs.items():
        if not {"rag", "full"} <= by_mode.keys():
            continue
        rag, full = by_mode["rag"]["summary"], by_mode["full"]["summary"]
        out += [f"## Full context vs. RAG: {provider} `{model}`, prompt {version}", "",
                "| Metric | RAG | Full context | Full ÷ RAG |", "|---|---|---|---|"]
        for key, label, kind, ratio in MODE_ROWS:
            r, f = rag.get(key), full.get(key)
            times = f"{float(f) / float(r):.1f}×" if ratio and r and f is not None else ""
            out.append(f"| {label} | {fmt(r, kind)} | {fmt(f, kind)} | {times} |")
        out.append("")
    return out


def _comparison(groups: list[dict]) -> list[str]:
    """One factual line per metric that differs between prompt versions of the same model."""
    out = []
    by_model: dict[tuple, list] = {}
    for g in groups:
        by_model.setdefault((g["provider"], g["model"], g["mode"]), []).append(g)
    many_modes = len({g["mode"] for g in groups}) > 1
    for (provider, model, mode), gs in by_model.items():
        if len(gs) < 2:
            where = f"{provider} `{model}`" + (f" ({mode})" if many_modes else "")
            out.append(f"- {where}: one prompt version only; run with `--prompts v1,v2` to compare.")
            continue
        for key, label, kind in [("word_f1", "Quality (word F1)", "f3"),
                                 ("consistency_identical", "Consistency (identical across runs)", "pct"),
                                 ("json_first_try", "Auditability (JSON valid on first reply)", "pct"),
                                 ("tokens_in_mean", "Cost (tokens in, mean)", "int")]:
            values = ", ".join(f"{g['prompt_version']} {fmt(g['summary'].get(key), kind)}" for g in gs)
            out.append(f"- {label}: {values}")
    out.append("- Every result lists the dictionary words and grammar rules put in the prompt "
               "(`words_used`, `rules_used`), so each output can be traced in both versions.")
    return out


PALETTE = ["#4269d0", "#efb118"]


def _bar_chart(path: Path, title: str, labels: list[str], series: list[list[float]], names: list[str],
               ymax: float | None) -> Path:
    """A small grouped bar chart as standalone SVG (no plotting dependency)."""
    width, height, left, bottom, top = 120 + 140 * len(labels), 300, 60, 60, 40
    plot_h = height - top - bottom
    top_value = ymax or max([v for s in series for v in s] + [1]) * 1.1
    bar_w = 100 / len(series)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" font-family="sans-serif" '
             f'font-size="12"><rect width="100%" height="100%" fill="white"/>',
             f'<text x="{left}" y="22" font-size="14" font-weight="bold">{escape(title)}</text>',
             f'<line x1="{left}" y1="{top + plot_h}" x2="{width - 20}" y2="{top + plot_h}" stroke="#888"/>']
    for i, label in enumerate(labels):
        x0 = left + 20 + i * 140
        for j, values in enumerate(series):
            h = plot_h * values[i] / top_value if top_value else 0
            x = x0 + j * bar_w
            parts.append(f'<rect x="{x:.1f}" y="{top + plot_h - h:.1f}" width="{bar_w - 4:.1f}" height="{h:.1f}" '
                         f'fill="{PALETTE[j % len(PALETTE)]}"/>')
            text = f"{values[i]:.3f}" if ymax == 1.0 else f"{values[i]:,.0f}"
            parts.append(f'<text x="{x + (bar_w - 4) / 2:.1f}" y="{top + plot_h - h - 4:.1f}" '
                         f'text-anchor="middle">{text}</text>')
        parts.append(f'<text x="{x0 + 50}" y="{top + plot_h + 18}" text-anchor="middle">{escape(label)}</text>')
    for j, name in enumerate(names if len(series) > 1 else []):
        parts.append(f'<rect x="{width - 120}" y="{12 + j * 16}" width="10" height="10" fill="{PALETTE[j]}"/>'
                     f'<text x="{width - 105}" y="{21 + j * 16}">{escape(name)}</text>')
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> dict:
    load_dotenv()
    parser = argparse.ArgumentParser(description="SCRUM-113: evaluate the RAG translator on the gold set.")
    parser.add_argument("--prompts", default="v1", help="comma-separated prompt versions (default v1)")
    parser.add_argument("--runs", type=int, default=3, help="runs per prompt version, for consistency (default 3)")
    parser.add_argument("--models", default=None,
                        help="comma-separated providers, optionally provider=model (default LLM_PROVIDER)")
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="first N gold sentences (default 25)")
    parser.add_argument("--probes", type=Path, default=DEFAULT_PROBES, help="Recall@k probe file")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--tag", default=None, help="output file name stem (default eval_<UTC time>)")
    parser.add_argument("--modes", default="rag",
                        help="comma-separated: rag, full (SCRUM-127 full-context baseline; needs a model loaded "
                             "with at least 40960 tokens of context). Default rag")
    parser.add_argument("--prompt-cache", choices=PROMPT_CACHE, default="unknown",
                        help="how the server's prompt caching was set for this run; recorded in the report, "
                             "not controlled from here (default unknown)")
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    if not modes or set(modes) - set(MODES):
        parser.error("--modes takes rag and/or full")

    t0 = time.perf_counter()
    results = evaluate(prompts=[p.strip() for p in args.prompts.split(",") if p.strip()], runs=args.runs,
                       models=parse_models(args.models), gold_path=args.gold, probes_path=args.probes,
                       out_dir=args.out, tag=args.tag, limit=args.limit, modes=modes,
                       prompt_cache=args.prompt_cache)
    print(f"\nWrote {args.out / results['tag']}.md (+ .csv, .json, .svg) in {time.perf_counter() - t0:.0f}s")
    for g in results["groups"]:
        s = g["summary"]
        print(f"{g['provider']} {g['model']} {g['mode']} {g['prompt_version']}: word F1 {fmt(s['word_f1'], 'f3')}, "
              f"exact {fmt(s['exact_match'], 'pct')}, fallbacks {s['fallbacks']}")
    return results


if __name__ == "__main__":
    main()
