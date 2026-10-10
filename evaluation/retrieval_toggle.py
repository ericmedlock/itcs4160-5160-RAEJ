"""E1: retrieval ablation. RT and YV with dictionary retrieval on vs off (off = the LLM gets the grammar only).

The back translation (target -> English) always gets the word analyses, so only the forward step changes."""

from evaluation.metrics import summarize_rt


def compare(on_rows: list[dict], off_rows: list[dict], threshold: float) -> dict:
    def stats(rows):
        rt = summarize_rt([r["rt"] for r in rows], threshold)
        yv = round(sum(r["yv"] for r in rows) / len(rows), 4) if rows else 0.0
        leak = round(sum(1 for r in rows if r.get("english_leak")) / len(rows), 4) if rows else 0.0
        return {"rt": rt, "yv_mean": yv, "english_leak_rate": leak, "errors": sum(1 for r in rows if "error" in r)}

    on, off = stats(on_rows), stats(off_rows)
    return {"on": on, "off": off, "rt_mean_delta": round(on["rt"]["mean"] - off["rt"]["mean"], 4),
            "yv_mean_delta": round(on["yv_mean"] - off["yv_mean"], 4)}
