"""Measure the vector-similarity threshold for one embedding model (the Phase 3 method, made repeatable).

  correct:   for each OOV synonym probe (oov_probes.json), the best similarity of an expected lexeme in the top 50
  negatives: for each word with no equivalent (threshold_negatives.json), the top-1 similarity
  threshold: the lowest 2-decimal cutoff above every negative, so an unknown word is never given a wrong meaning

Usage: python -m evaluation.threshold_probe [--embedding-provider ollama] [--lang-code <code>]
Writes evaluation/results/threshold_<model>.json.
"""

import argparse
import json
import math
import os
import statistics
from pathlib import Path

from app.llm.embeddings import get_embedder
from app.registry import LanguageRegistry, resolve_lang_code
from app.services.vector_service import PgVectorSearcher, query_text
from db.connection import connect

HERE = Path(__file__).resolve().parent
PROBES = HERE / "test_sentences" / "oov_probes.json"
NEGATIVES = HERE / "test_sentences" / "threshold_negatives.json"


def choose_threshold(correct: list[float], negatives: list[float]) -> dict:
    max_negative = max(negatives, default=None)
    threshold = 0.0 if max_negative is None else round(math.floor(round(max_negative * 100, 6)) / 100 + 0.01, 2)
    return {"threshold": threshold, "kept": sum(s >= threshold for s in correct), "correct": len(correct), "max_negative": max_negative}


def measure(searcher, registry: LanguageRegistry) -> dict:
    rows, correct = [], []
    for p in json.loads(PROBES.read_text())["probes"]:
        expected = {lx.lexeme_id for lx, _ in registry.lexicon.by_gloss.get(p["expected"], [])}
        hits = searcher.search(query_text(p["probe"], p["pos"]), top=50)
        rank = next((i + 1 for i, h in enumerate(hits) if h.lexeme_id in expected), None)
        sim = next((round(h.similarity, 3) for h in hits if h.lexeme_id in expected), None)
        if sim is not None:
            correct.append(sim)
        rows.append({"probe": p["probe"], "expected": p["expected"], "rank": rank, "similarity": sim,
                     "top1": f"{hits[0].spelling} '{hits[0].gloss}' {hits[0].similarity:.3f}" if hits else None})
    negatives = []
    for n in json.loads(NEGATIVES.read_text())["probes"]:
        top = searcher.search(query_text(n["probe"], n["pos"]), top=1)[0]
        negatives.append({"probe": n["probe"], "top1": f"{top.spelling} '{top.gloss}'", "similarity": round(top.similarity, 3)})
    choice = choose_threshold(correct, [n["similarity"] for n in negatives])
    return {
        "model": searcher.model, "probes": rows, "negatives": negatives, **choice,
        "r5": sum(1 for r in rows if r["rank"] and r["rank"] <= 5), "n": len(rows),
        "correct_min": min(correct), "correct_median": statistics.median(correct),
        "negative_range": [min(n["similarity"] for n in negatives), max(n["similarity"] for n in negatives)],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--embedding-provider", default=os.environ.get("EMBEDDING_PROVIDER", "lmstudio"))
    parser.add_argument("--lang-code", default=os.environ.get("RAEJ_LANG_CODE"), help="default: RAEJ_LANG_CODE, or the only language loaded")
    args = parser.parse_args()
    conn = connect()
    try:
        registry = LanguageRegistry.load(conn, resolve_lang_code(conn, args.lang_code))
    finally:
        conn.close()
    embedder = get_embedder(args.embedding_provider)
    result = measure(PgVectorSearcher(connect, embedder, registry.lang_id), registry)
    out = HERE / "results" / f"threshold_{embedder.model.replace('/', '_')}.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"model {result['model']}: R@5 {result['r5']}/{result['n']}; correct-match similarity min {result['correct_min']:.3f} "
          f"median {result['correct_median']:.3f}; negatives {result['negative_range'][0]:.3f}-{result['negative_range'][1]:.3f}")
    print(f"threshold {result['threshold']:.2f} rejects all negatives and keeps {result['kept']}/{result['correct']} correct matches")
    for n in result["negatives"]:
        print(f"  negative {n['probe']:<11} -> {n['top1']} {n['similarity']:.3f}")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
