"""
SCRUM-160: the official gold evaluation (evaluation/results/official_*.json), one direction per run.

    python -m evaluation.official_eval evaluation/results/<name>.json en     # English -> Yopowi
    python -m evaluation.official_eval evaluation/results/<name>.json rev    # Yopowi -> English

Calls the translator directly (router.gather / gather_foreign + translator.translate, RAG, prompt v1) on
the 25 reviewed gold sentences, with the settings in .env; no fact_translation rows are written. Load the
model with parallel = 1 first (README.md section 3). Each row records the output, its scores and, for a
request that couldn't be translated, the fallback_code (e.g. llm_bad_reply, empty_translation; output is
then ""). The summary has word F1, exact, order-only, UNK, corpus chrF++ and "translated" (rows with a
non-fallback, non-empty output).
"""

from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
GOLD = ROOT / "data" / "gold_set.json"
SENTENCES = 25
LANG = "yopowi"


def run_one(gold: dict, way: str) -> dict:
    from app.controller import router, translator
    from evaluation import chrf, metrics

    src, ref = (gold["en"], gold["yo"]) if way == "en" else (gold["yo"], gold["en"])
    start = time.time()
    try:
        if way == "en":
            words, rules, oov, lookups = router.gather(src, LANG)
            run = translator.translate(src, "en_to_target", words, rules, lang=LANG,
                                       unknown_words=[o.term for o in oov], lookups=lookups)
        else:
            words, rules, oov, analyses = router.gather_foreign(src, LANG)
            run = translator.translate(src, "target_to_en", words, rules, lang=LANG,
                                       unknown_words=[o.term for o in oov], analyses=analyses)
        res, out = run.result, run.result.translated_text
        row = dict(id=gold["id"], src=src, gold=ref, output=out, fallback_code=res.fallback_code,
                   unk=metrics.unk_count(out), f1=round(metrics.word_f1(out, ref), 3),
                   exact=metrics.exact_match(out, ref), order_only=metrics.order_only_match(out, ref),
                   chrf=round(chrf.sentence(out, ref), 1), n_rules=len(rules), rules=[r.rule_key for r in rules],
                   unverified=res.unverified_words, missing=res.missing_words, lookup_misses=res.lookup_misses,
                   tokens_in=run.tokens_in, tokens_out=run.tokens_out)
    except Exception as exc:  # one failed sentence must not end the run; it is recorded
        row = dict(id=gold["id"], src=src, gold=ref, output="", fallback_code="error", unk=0, f1=0.0, exact=False,
                   order_only=False, chrf=0.0, n_rules=0, rules=[], error=f"{type(exc).__name__}: {exc}"[:300])
    row["secs"] = round(time.time() - start, 1)
    return row


def summarize(rows: list[dict], way: str) -> dict:
    from evaluation import chrf, metrics

    corpus = chrf.summary([(0, r["output"], r["gold"]) for r in rows])["chrf_mean"]
    return dict(direction=way, f1=round(metrics.mean([r["f1"] for r in rows]), 4),
                exact=sum(r["exact"] for r in rows), order_only=sum(r["order_only"] for r in rows),
                unk_total=sum(r["unk"] for r in rows), sentences_with_unk=sum(1 for r in rows if r["unk"]),
                chrf_corpus=round(corpus, 2),
                translated=sum(1 for r in rows if not r.get("fallback_code") and r["output"].strip()),
                fallback_codes=dict(Counter(r["fallback_code"] for r in rows if r.get("fallback_code"))),
                unverified_sentences=sum(1 for r in rows if r.get("unverified")),
                missing_sentences=sum(1 for r in rows if r.get("missing")))


def main(argv: list[str] | None = None) -> dict:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2 or args[1] not in ("en", "rev"):
        raise SystemExit("usage: python -m evaluation.official_eval <out.json> en|rev")
    out, way = Path(args[0]), args[1]
    load_dotenv(ROOT / ".env")
    gold = json.loads(GOLD.read_text(encoding="utf-8"))["sentences"][:SENTENCES]
    rows = []
    for sentence in gold:
        rows.append(run_one(sentence, way))
        r = rows[-1]
        print(r["id"], f'{r["f1"]:.2f}', r["output"] or f'({r["fallback_code"]})', flush=True)
    summary = summarize(rows, way)
    out.write_text(json.dumps(dict(summary=summary, rows=rows), ensure_ascii=False, indent=1))
    print("SUMMARY", json.dumps(summary))
    return summary


if __name__ == "__main__":
    main()
