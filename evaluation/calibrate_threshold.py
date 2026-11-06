"""
SCRUM-126: calibrate SIMILARITY_THRESHOLD for the configured embedding model.

    python -m evaluation.calibrate_threshold \
        --from evaluation/results/threshold_text-embedding-nomic-embed-text-v1.5_2026-11-05.json \
        [--out evaluation/results/threshold_<model>_<date>.json] [--note "..."]

Reads the synonym probes and the negatives (English words with no Yopowi
equivalent) from an existing threshold file, scores them with vector search
on the vectors in sense_embedding for the configured model (EMBED_PROVIDER /
EMBED_MODEL), and applies the rule used since Oct 15:

    threshold = the next 0.01 step above the highest-scoring negative

so no negative would pass. Prints the summary; with --out, writes a file in
the same format as the input. Needs the database and the embedding server.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from contextlib import closing
from datetime import date
from pathlib import Path

LANG = "yopowi"
SEARCH_DEPTH = 50  # words ranked per probe when looking for the expected one


def threshold_rule(max_negative: float) -> float:
    """The next 0.01 step above the highest-scoring negative."""
    return round(math.floor(round(max_negative * 100, 6)) / 100 + 0.01, 2)


def summarize(probes: list[dict], negatives: list[dict]) -> dict:
    """Threshold and counts from scored probes ({similarity, rank}) and negatives ({similarity}).

    correct: probes whose expected word was found at all; kept: those at or
    above the threshold; r5: expected word in the top 5.
    """
    if not negatives:
        raise ValueError("at least one negative is needed to set a threshold")
    max_neg = max(n["similarity"] for n in negatives)
    threshold = threshold_rule(max_neg)
    sims = [p["similarity"] for p in probes if p.get("similarity") is not None]
    return {
        "threshold": threshold,
        "kept": sum(s >= threshold for s in sims),
        "correct": len(sims),
        "max_negative": max_neg,
        "r5": sum(1 for p in probes if p.get("rank") and p["rank"] <= 5),
        "n": len(probes),
        "correct_min": min(sims) if sims else None,
        "correct_median": round(statistics.median(sims), 3) if sims else None,
        "negative_range": [min(n["similarity"] for n in negatives), max_neg],
    }


def measure(probe_words: list[dict], negative_words: list[str], *, embedder=None) -> tuple[list[dict], list[dict]]:
    """Score every probe and negative with vector search only (no exact gloss match, no cutoff)."""
    from app import db
    from app.services.dictionary_service import lookup_by_gloss
    from app.services.vector_service import semantic_search

    probes, negatives = [], []
    with closing(db.connect()) as conn:
        for p in probe_words:
            with conn:
                expected = {x.lexeme_id for x, _ in lookup_by_gloss(p["expected"], lang=LANG, conn=conn)}
                hits = semantic_search(p["probe"], lang=LANG, conn=conn, top_k=SEARCH_DEPTH, threshold=-1.0,
                                       vector_only=True, embedder=embedder)
            rank = next((i for i, h in enumerate(hits, 1) if h.lexeme_id in expected), None)
            sim = next((h.score for h in hits if h.lexeme_id in expected), None)
            probes.append({"probe": p["probe"], "expected": p["expected"], "rank": rank,
                           "similarity": round(sim, 3) if sim is not None else None,
                           "top1": f"{hits[0].spelling} '{hits[0].gloss}' {hits[0].score:.3f}" if hits else None})
        for word in negative_words:
            with conn:
                hits = semantic_search(word, lang=LANG, conn=conn, top_k=1, threshold=-1.0, vector_only=True,
                                       embedder=embedder)
            negatives.append({"probe": word, "top1": f"{hits[0].spelling} '{hits[0].gloss}'",
                              "similarity": round(hits[0].score, 3)})
    return probes, negatives


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description="Calibrate SIMILARITY_THRESHOLD for the configured embedding model.")
    parser.add_argument("--from", dest="source", type=Path, required=True,
                        help="threshold file whose probes and negatives are reused")
    parser.add_argument("--out", type=Path, default=None, help="write the result here (same format)")
    parser.add_argument("--note", default="", help="note stored in the output file")
    args = parser.parse_args(argv)

    source = json.loads(args.source.read_text(encoding="utf-8"))
    if not source.get("probes") or not source.get("negatives"):
        raise SystemExit(f"{args.source}: needs 'probes' and 'negatives'")

    from app.ingestion.embedder import Embedder

    embedder = Embedder()
    probes, negatives = measure([{"probe": p["probe"], "expected": p["expected"]} for p in source["probes"]],
                                [n["probe"] for n in source["negatives"]], embedder=embedder)
    summary = summarize(probes, negatives)
    result = {"model": embedder.settings.model, "date": date.today().isoformat(), "note": args.note,
              "probes": probes, "negatives": negatives, **summary}
    print(json.dumps({"model": embedder.model_key, **summary}, indent=2))
    closest = max(negatives, key=lambda n: n["similarity"])
    print(f"closest negative: {closest['probe']} -> {closest['top1']} {closest['similarity']}")
    if args.out:
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {args.out}")
    return result


if __name__ == "__main__":
    main()
