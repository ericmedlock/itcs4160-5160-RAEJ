"""R@5: for out-of-vocabulary synonym probes, does the expected word appear in the vector top 5?"""

from app.registry import LanguageRegistry
from app.services.vector_service import query_text


def recall_at_k(searcher, registry: LanguageRegistry, probes: list[dict], k: int = 5) -> dict:
    rows = []
    for probe in probes:
        expected = {lx.lexeme_id for lx, _ in registry.lexicon.by_gloss.get(probe["expected"], [])}
        hits = searcher.search(query_text(probe["probe"], probe["pos"]), top=k)
        rank = next((i for i, h in enumerate(hits, start=1) if h.lexeme_id in expected), None)
        rows.append({"probe": probe["probe"], "expected": probe["expected"], "hit": rank is not None, "rank": rank,
                     "top": [(h.spelling, h.gloss, round(h.similarity, 3)) for h in hits]})
    hits = sum(1 for r in rows if r["hit"])
    return {"k": k, "recall": round(hits / len(rows), 4) if rows else 0.0, "hits": hits, "n": len(rows), "rows": rows}
