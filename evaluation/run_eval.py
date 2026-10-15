"""Run the evaluation suite (build plan 8.6) and write evaluation/results/<tag>.json + fact_translation rows.

Usage: python -m evaluation.run_eval --provider lmstudio --tag <run-name> [--context N] [--limit N] [--skip-e1] [--skip-e2] [--skip-r5]
Each run is one dim_run row (by tag; re-running a tag replaces its fact rows).
"""

import argparse
import datetime as dt
import json
import os
import statistics
import time
from pathlib import Path

from app.analytics import log_translation, register_run
from app.controller.router import TranslationEngine
from app.controller.translator import PROMPT_VERSION, TEMPLATE_HASH
from app.grammar import SqlGrammarSource
from app.llm.client import get_llm_client
from app.llm.embeddings import get_embedder
from app.registry import LanguageRegistry, resolve_lang_code
from app.services.vector_service import DEFAULT_THRESHOLD, PgVectorSearcher
from db.connection import connect
from evaluation.held_out_accuracy import accepted_spellings, e2_correct, sample_e2_lexemes
from evaluation.metrics import percentile, summarize_rt
from evaluation.recall import recall_at_k
from evaluation.retrieval_toggle import compare
from evaluation.round_trip import run_round_trip

HERE = Path(__file__).resolve().parent
SENTENCES = HERE / "test_sentences" / "reference_sentences.json"
PROBES = HERE / "test_sentences" / "oov_probes.json"
RESULTS = HERE / "results"
STAGES = ("parse_ms", "retrieve_ms", "llm_ms", "back_ms", "total_ms")


def _log(conn, engine, provider, row, retrieval, e2=None, run_id=None):
    outcome = row.get("outcome")
    log_translation(
        conn, lang_id=engine.registry.lang_id, provider=provider, model=engine.llm.model, prompt_version=PROMPT_VERSION,
        template_hash=TEMPLATE_HASH, direction="en_to_target", retrieval_enabled=retrieval,
        source_text=row.get("english") or row.get("gloss"), output_text=row.get("forward") or row.get("output"),
        latency_ms=(row.get("timings") or {}).get("total_ms"), tokens_in=row.get("tokens_in"), tokens_out=row.get("tokens_out"),
        oov_count=len(outcome.oov) if outcome else None, e2_accuracy=e2, e3_roundtrip=row.get("rt"),
        run_id=run_id, item_id=row.get("id") or row.get("gloss"), validity=row.get("yv"),
        status="ERROR" if row.get("error") else "OK",
    )


def latency(rows: list[dict]) -> dict:
    timed = [r["timings"] for r in rows if r.get("timings")]
    out = {}
    for stage in STAGES:
        values = [t.get(stage, 0) for t in timed]
        if values:
            out[stage] = {"p50": round(percentile(values, 50)), "p95": round(percentile(values, 95)), "mean": round(statistics.fmean(values))}
    return out


def summary_table(results: dict) -> str:
    rt = results["rt"]["summary"]
    lines = ["| ID | Metric | Result |", "|---|---|---|",
             f"| RT | Round-trip fuzzy score (retrieval on) | mean {rt['mean']:.3f} · median {rt['median']:.3f} · pass rate {rt['pass_rate']:.0%} (≥{rt['threshold']}) · n={rt['n']} |",
             f"| RT-F1 | Lemma-set F1 (retrieval on) | mean {results['rt']['f1_mean']:.3f} |",
             f"| YV | {results.get('lang_name', 'Target-language')} validity rate (retrieval on) | mean {results['rt']['yv_mean']:.3f} |"]
    if "e1" in results:
        e1 = results["e1"]
        lines.append(f"| E1 | Retrieval on vs off | RT {e1['on']['rt']['mean']:.3f} vs {e1['off']['rt']['mean']:.3f} (Δ {e1['rt_mean_delta']:+.3f}) · "
                     f"YV {e1['on']['yv_mean']:.3f} vs {e1['off']['yv_mean']:.3f} (Δ {e1['yv_mean_delta']:+.3f}) · "
                     f"English left in [brackets] {e1['on']['english_leak_rate']:.0%} vs {e1['off']['english_leak_rate']:.0%} |")
    if "e2" in results:
        e2 = results["e2"]
        lines.append(f"| E2 | Dictionary word accuracy | {e2['correct']}/{e2['n']} = {e2['accuracy']:.1%} (seed {e2['seed']}) |")
    if "r5" in results:
        r5 = results["r5"]
        lines.append(f"| R@5 | Retrieval recall, OOV probes | {r5['hits']}/{r5['n']} = {r5['recall']:.1%} |")
    lat = results["latency"]
    if lat:
        stages = " · ".join(f"{k.removesuffix('_ms')} p50 {v['p50']} ms" for k, v in lat.items() if k != "total_ms")
        lines.append(f"| LAT | End-to-end round trip | p50 {lat['total_ms']['p50']} ms · p95 {lat['total_ms']['p95']} ms · {stages} |")
    return "\n".join(lines)


def _strip(rows):
    return [{k: v for k, v in r.items() if k != "outcome"} for r in rows]


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(prog="python -m evaluation.run_eval")
    parser.add_argument("--provider", default=os.environ.get("LLM_PROVIDER", "lmstudio"))
    parser.add_argument("--tag", required=True)
    parser.add_argument("--lang-code", default=os.environ.get("RAEJ_LANG_CODE"), help="default: RAEJ_LANG_CODE, or the only language loaded")
    parser.add_argument("--limit", type=int, default=None, help="only the first N reference sentences")
    parser.add_argument("--e2-n", type=int, default=200)
    parser.add_argument("--seed", type=int, default=4160)
    parser.add_argument("--rt-threshold", type=float, default=0.80)
    parser.add_argument("--skip-e1", action="store_true")
    parser.add_argument("--skip-e2", action="store_true")
    parser.add_argument("--skip-r5", action="store_true")
    parser.add_argument("--context", type=int, default=None, help="the LLM server's context length for this run, recorded in dim_run")
    args = parser.parse_args(argv)

    started = time.perf_counter()
    conn = connect()
    args.lang_code = resolve_lang_code(conn, args.lang_code)
    registry = LanguageRegistry.load(conn, args.lang_code)
    llm = get_llm_client(args.provider)
    embedder = get_embedder()
    vector = PgVectorSearcher(connect, embedder, registry.lang_id)
    engine = TranslationEngine(registry, llm, vector, DEFAULT_THRESHOLD, grammar=SqlGrammarSource(connect, args.lang_code))
    sentences = json.loads(SENTENCES.read_text())["sentences"][: args.limit]
    run_id = register_run(conn, tag=args.tag, suite="standard", context_length=args.context,
                          settings={"provider": args.provider, "embed_model": embedder.model, "limit": args.limit})

    results = {"tag": args.tag, "started_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
               "provider": args.provider, "model": llm.model, "embed_model": embedder.model, "prompt_version": PROMPT_VERSION,
               "vector_threshold": DEFAULT_THRESHOLD, "lang": args.lang_code, "lang_name": registry.name, "registry_counts": registry.counts}

    def progress(label, i, n, row):
        print(f"[{label} {i}/{n}] {row.get('english', row.get('gloss'))!r} -> {row.get('forward', row.get('output'))!r} "
              f"| back {row.get('back')!r} | rt {row.get('rt')} yv {row.get('yv')} {row.get('error', '')}", flush=True)

    on_rows = []
    for i, sentence in enumerate(sentences, 1):
        row = run_round_trip(engine, sentence, retrieval=True)
        on_rows.append(row)
        progress("RT on", i, len(sentences), row)
        _log(conn, engine, args.provider, row, True, run_id=run_id)
    results["rt"] = {"summary": summarize_rt([r["rt"] for r in on_rows], args.rt_threshold),
                     "f1_mean": round(statistics.fmean(r["f1"] for r in on_rows), 4) if on_rows else 0.0,
                     "yv_mean": round(statistics.fmean(r["yv"] for r in on_rows), 4) if on_rows else 0.0,
                     "rows": _strip(on_rows)}
    results["latency"] = latency(on_rows)

    if not args.skip_e1:
        off_rows = []
        for i, sentence in enumerate(sentences, 1):
            row = run_round_trip(engine, sentence, retrieval=False)
            off_rows.append(row)
            progress("RT off", i, len(sentences), row)
            _log(conn, engine, args.provider, row, False, run_id=run_id)
        results["e1"] = {**compare(on_rows, off_rows, args.rt_threshold), "off_rows": _strip(off_rows)}

    if not args.skip_e2:
        rows, correct = [], 0
        sample = sample_e2_lexemes(registry, args.e2_n, args.seed)
        for i, lexeme in enumerate(sample, 1):
            gloss = lexeme.senses[0].gloss_norm
            row = {"gloss": gloss, "expected": sorted(accepted_spellings(lexeme, registry))}
            try:
                outcome = engine.translate(gloss, "en", registry.code)
                row.update(output=outcome.translation, timings=outcome.timings, tokens_in=outcome.tokens_in, tokens_out=outcome.tokens_out)
                row["correct"] = e2_correct(outcome.translation, lexeme, registry)
                row["outcome"] = outcome
            except Exception as exc:  # noqa: BLE001
                row.update(output=None, correct=False, error=f"{type(exc).__name__}: {exc}")
            correct += row["correct"]
            rows.append(row)
            if i % 20 == 0 or i == len(sample):
                print(f"[E2 {i}/{len(sample)}] correct so far {correct}", flush=True)
            _log(conn, engine, args.provider, row, True, e2=1.0 if row["correct"] else 0.0, run_id=run_id)
        results["e2"] = {"n": len(rows), "correct": correct, "accuracy": round(correct / len(rows), 4) if rows else 0.0,
                         "seed": args.seed, "rows": _strip(rows)}

    if not args.skip_r5:
        results["r5"] = recall_at_k(vector, registry, json.loads(PROBES.read_text())["probes"])

    results["seconds"] = round(time.perf_counter() - started, 1)
    results["summary_table"] = summary_table(results)
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{args.tag}.json"
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False, default=str))
    conn.close()
    print(f"\nResults written to {out} ({results['seconds']} s)\n")
    print(results["summary_table"])
    return results


if __name__ == "__main__":
    main()
