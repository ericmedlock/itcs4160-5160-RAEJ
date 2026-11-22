"""
System evaluation of the deployed stack (SCRUM-117): performance, robustness.

Run it in the app image, on the compose network, with the repo mounted:

    docker compose run --rm --no-deps -v "${PWD}:/srv" -w /srv python-app \\
        python -m evaluation.system_eval <command> [options]

Commands:
    perf        Send the gold sentences through POST /api/translate (HTTP, not
                the internal functions). End-to-end latency (median, p95) and the
                per-stage breakdown from the response's timings_ms; names the
                bottleneck.
    scale       Retrieval time at 1x and at 10x the dictionary, in a throwaway
                copy of the database (CREATE DATABASE ... TEMPLATE), dropped at
                the end. The app's database is never written to. Copying needs
                the app's connections closed: docker compose stop python-app
                first, docker compose start python-app after.
    robustness  Each failure case once. Without --case: the input cases (empty,
                2,000 characters, only unknown words). With
                --case llm_down | wrong_key | postgres_down: one translation after
                you have broken that dependency yourself (steps below).

    Manual cases (do the step, run the case, then undo the step):
      llm_down       set DOCKER_LLM_BASE_URL in .env to a wrong port, docker compose up -d
      wrong_key      set LLM_API_KEY in .env to a wrong value, docker compose up -d
      postgres_down  docker compose stop postgres  (afterwards: docker compose start postgres)

Results are merged into evaluation/results/sprint5/system_eval.json (one key
per command; robustness keyed by case). Nothing printed or saved contains an
LLM URL, host or key: only what the API itself returns.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_GOLD = REPO_ROOT / "data" / "gold_set.json"
DEFAULT_OUT = REPO_ROOT / "evaluation" / "results" / "sprint5" / "system_eval.json"
DEFAULT_URL = "http://python-app:8000"  # the app, seen from another container on the compose network
STAGES = ("parse", "retrieval", "prompt", "llm")
TIMEOUT = 330  # seconds; two LLM attempts at the default LLM_TIMEOUT_SECONDS=120, plus retrieval

SAMPLE = "My mother will buy a blue umbrella at the market."
INPUT_CASES = {
    "empty": "",
    "long_2000": ("The old man walks to the river with his dog every morning. " * 40)[:2000],
    "unknown_only": "Blorf snazzles the quimbly frotz.",
}
MANUAL_CASES = ("llm_down", "wrong_key", "postgres_down")


# --- statistics -----------------------------------------------------------------

def percentile(values: list[float], q: float) -> float | None:
    """The q-th percentile (0-100), linear between the closest ranks; None for no values."""
    if not values:
        return None
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q / 100
    low, high = math.floor(pos), math.ceil(pos)
    return ordered[low] + (ordered[high] - ordered[low]) * (pos - low)


def summarize(values: list[float]) -> dict:
    return {"n": len(values),
            "median": round(statistics.median(values), 1) if values else None,
            "p95": round(percentile(values, 95), 1) if values else None}


def bottleneck(stage_medians: dict[str, float | None]) -> str | None:
    """The stage with the largest median time."""
    known = {stage: ms for stage, ms in stage_medians.items() if ms is not None}
    return max(known, key=known.get) if known else None


# --- HTTP -----------------------------------------------------------------------

def translate(base_url: str, text: str) -> dict:
    """One POST /api/translate (English -> yopowi, RAG): status, body, client wall time, or the error."""
    start = time.perf_counter()
    try:
        response = requests.post(f"{base_url}/api/translate", timeout=TIMEOUT,
                                 json={"text": text, "direction": "en_to_target", "lang": "yopowi"})
    except requests.RequestException as exc:
        return {"status": None, "body": None, "error": type(exc).__name__,
                "wall_ms": round((time.perf_counter() - start) * 1000)}
    try:
        body = response.json()
    except ValueError:
        body = response.text[:300]
    return {"status": response.status_code, "body": body, "error": None,
            "wall_ms": round((time.perf_counter() - start) * 1000)}


def health(base_url: str) -> dict | str:
    try:
        return requests.get(f"{base_url}/health", timeout=15).json()
    except (requests.RequestException, ValueError) as exc:
        return f"unreachable ({type(exc).__name__})"


def classify(call: dict) -> str:
    """How the stack handled a request.

    crash: no HTTP response, or a 500 that isn't the API's named configuration
    error (an unhandled exception). Everything else is a handled outcome.
    """
    status, body = call["status"], call["body"]
    if status is None:
        return "crash"
    if status == 500:
        detail = body.get("detail", "") if isinstance(body, dict) else ""
        return "config error (500)" if str(detail).startswith("Configuration error") else "crash"
    if status == 200:
        return "fallback" if isinstance(body, dict) and body.get("is_fallback") else "translated"
    return f"rejected ({status})" if status < 500 else f"unavailable ({status})"


# --- results file ---------------------------------------------------------------

def save(out: Path, key: str, value) -> None:
    results = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    if key == "robustness":
        results.setdefault("robustness", {}).update(value)
    else:
        results[key] = value
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_sentences(path: Path) -> list[str]:
    return [s["en"] for s in json.loads(path.read_text(encoding="utf-8"))["sentences"]]


# --- perf -----------------------------------------------------------------------

def perf(base_url: str, sentences: list[str], runs: int) -> dict:
    state = health(base_url)
    if not isinstance(state, dict) or state.get("status") != "ok":
        raise SystemExit(f"/health is not ok, fix the stack first: {state}")
    calls = []
    for run in range(1, runs + 1):
        for i, text in enumerate(sentences, 1):
            call = translate(base_url, text)
            body = call["body"] if isinstance(call["body"], dict) else {}
            calls.append({"run": run, "sentence": text, "status": call["status"], "outcome": classify(call),
                          "wall_ms": call["wall_ms"], "latency_ms": body.get("latency_ms"),
                          "timings_ms": body.get("timings_ms"), "output": body.get("translated_text"),
                          "unknown_words": body.get("unknown_words")})
            print(f"run {run} sentence {i}/{len(sentences)}: {calls[-1]['outcome']} {call['wall_ms']} ms")
    ok = [c for c in calls if c["outcome"] == "translated" and c["timings_ms"]]
    stages = {stage: summarize([c["timings_ms"][stage] for c in ok]) for stage in STAGES}
    return {
        "date": now(), "model": state.get("model"), "provider": state.get("llm_provider"),
        "runs": runs, "calls": len(calls), "translated": len(ok),
        "outcomes": {o: sum(c["outcome"] == o for c in calls) for o in sorted({c["outcome"] for c in calls})},
        "end_to_end_ms": summarize([c["wall_ms"] for c in ok]),
        "server_latency_ms": summarize([c["latency_ms"] for c in ok]),
        "stages_ms": stages,
        "bottleneck": bottleneck({stage: s["median"] for stage, s in stages.items()}),
        "calls_detail": calls,
    }


# --- scale ----------------------------------------------------------------------

CLONE_SQL = [
    """INSERT INTO lexeme (lang_id, spelling, ipa, pos_code, raw_english, sense_count, is_derived, source,
                          source_row_hash)
       SELECT lang_id, spelling, ipa, pos_code, raw_english, sense_count, is_derived, source,
              source_row_hash || %(tag)s
       FROM lexeme WHERE source_row_hash NOT LIKE '%%#clone%%'""",
    """INSERT INTO sense (lexeme_id, sense_order, gloss, gloss_norm, qualifier)
       SELECT n.lexeme_id, s.sense_order, s.gloss, s.gloss_norm, s.qualifier
       FROM sense s
       JOIN lexeme o ON o.lexeme_id = s.lexeme_id
       JOIN lexeme n ON n.lang_id = o.lang_id AND n.source_row_hash = o.source_row_hash || %(tag)s""",
    """INSERT INTO sense_embedding (sense_id, model, embed_text, embedding)
       SELECT ns.sense_id, e.model, e.embed_text, e.embedding
       FROM sense_embedding e
       JOIN sense os ON os.sense_id = e.sense_id
       JOIN lexeme o ON o.lexeme_id = os.lexeme_id
       JOIN lexeme n ON n.lang_id = o.lang_id AND n.source_row_hash = o.source_row_hash || %(tag)s
       JOIN sense ns ON ns.lexeme_id = n.lexeme_id AND ns.sense_order = os.sense_order""",
]
COUNT_SQL = "SELECT (SELECT count(*) FROM lexeme), (SELECT count(*) FROM sense), (SELECT count(*) FROM sense_embedding)"


def throwaway_name(source_db: str) -> str:
    name = f"{source_db}_scale_tmp"
    if name == source_db:
        raise SystemExit("The throwaway database name must differ from POSTGRES_DB")
    return name


def time_retrieval(sentences: list[str], llm) -> list[float]:
    """The response's "retrieval" stage for each sentence (router.gather), after one warm-up call."""
    from app.controller import router

    def one(text: str) -> float:
        stage_ms = {}
        token = router._stage_ms.set(stage_ms)
        try:
            router.gather(text, "yopowi", llm)
        finally:
            router._stage_ms.reset(token)
        return stage_ms["retrieval"]

    one(sentences[0])
    return [round(one(text), 1) for text in sentences]


def scale(sentences: list[str], factor: int) -> dict:
    import psycopg2
    import psycopg2.errors

    from app import db
    from app.llm.client import get_llm_client
    from app.services import grammar_service

    db.connect().close()  # loads .env, fails early if Postgres is down
    source_db = os.environ.get("POSTGRES_DB", "appdb")
    tmp = throwaway_name(source_db)
    admin = psycopg2.connect(host=os.getenv("POSTGRES_HOST", "localhost"), port=int(os.getenv("POSTGRES_PORT", "5432")),
                             user=os.getenv("POSTGRES_USER"), password=os.getenv("POSTGRES_PASSWORD"), dbname="postgres")
    admin.autocommit = True
    llm = get_llm_client()  # select_rules asks it about an ambiguous verb, as in the API
    try:
        with admin.cursor() as cur:
            cur.execute(f'DROP DATABASE IF EXISTS "{tmp}"')
            try:
                cur.execute(f'CREATE DATABASE "{tmp}" TEMPLATE "{source_db}"')
            except psycopg2.errors.ObjectInUse:
                raise SystemExit(f"{source_db} is in use; run docker compose stop python-app first "
                                 "(docker compose start python-app afterwards)") from None
        os.environ["POSTGRES_DB"] = tmp
        grammar_service.close_pool()
        with closing(db.connect()) as conn, conn, conn.cursor() as cur:
            cur.execute(COUNT_SQL)
            before = cur.fetchone()
        print(f"1x: {before[0]} lexemes, {before[1]} senses, {before[2]} vectors; timing retrieval ...")
        one_x = time_retrieval(sentences, llm)

        print(f"cloning to {factor}x ...")
        with closing(db.connect()) as conn, conn, conn.cursor() as cur:
            for k in range(1, factor):
                for sql in CLONE_SQL:
                    cur.execute(sql, {"tag": f"#clone{k}"})
            cur.execute(COUNT_SQL)
            after = cur.fetchone()
        with closing(db.connect()) as conn:
            conn.autocommit = True
            conn.cursor().execute("ANALYZE")
        grammar_service.close_pool()
        print(f"{factor}x: {after[0]} lexemes, {after[1]} senses, {after[2]} vectors; timing retrieval ...")
        n_x = time_retrieval(sentences, llm)
    finally:
        os.environ["POSTGRES_DB"] = source_db
        grammar_service.close_pool()
        with admin.cursor() as cur:
            cur.execute(f'DROP DATABASE IF EXISTS "{tmp}" WITH (FORCE)')
        admin.close()

    names = ("lexemes", "senses", "vectors")
    return {
        "date": now(), "factor": factor, "sentences": len(sentences),
        "rows_1x": dict(zip(names, before)), f"rows_{factor}x": dict(zip(names, after)),
        "retrieval_ms_1x": summarize(one_x), f"retrieval_ms_{factor}x": summarize(n_x),
        "per_sentence_ms": [{"sentence": s, "1x": a, f"{factor}x": b} for s, a, b in zip(sentences, one_x, n_x)],
    }


# --- robustness -----------------------------------------------------------------

def robustness_case(base_url: str, case: str, text: str, note: str | None) -> dict:
    before = health(base_url)
    call = translate(base_url, text)
    body = call["body"]
    if isinstance(body, dict):  # keep the parts that show the behavior
        body = {k: body[k] for k in ("translated_text", "is_fallback", "fallback_code", "fallback_reason",
                                     "unknown_words", "detail") if k in body}
    return {"date": now(), "input": text if len(text) <= 80 else f"{text[:60]}... ({len(text)} chars)",
            "status": call["status"], "error": call["error"], "outcome": classify(call), "wall_ms": call["wall_ms"],
            "response": body, "health_before": before, "health_after": health(base_url), "note": note}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("perf", "scale", "robustness"))
    parser.add_argument("--base-url", default=DEFAULT_URL)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--runs", type=int, default=1, help="perf: passes over the gold sentences")
    parser.add_argument("--factor", type=int, default=10, help="scale: dictionary copies")
    parser.add_argument("--case", choices=MANUAL_CASES, help="robustness: the dependency you broke")
    parser.add_argument("--note", help="robustness: how the case was set up")
    args = parser.parse_args(argv)
    base_url = args.base_url.rstrip("/")

    if args.command == "perf":
        result = perf(base_url, load_sentences(args.gold), args.runs)
        print(json.dumps({k: v for k, v in result.items() if k != "calls_detail"}, indent=2))
        save(args.out, "perf", result)
    elif args.command == "scale":
        result = scale(load_sentences(args.gold), args.factor)
        print(json.dumps({k: v for k, v in result.items() if k != "per_sentence_ms"}, indent=2))
        save(args.out, "scale", result)
    else:
        cases = {args.case: SAMPLE} if args.case else INPUT_CASES
        results = {}
        for case, text in cases.items():
            results[case] = robustness_case(base_url, case, text, args.note)
            print(f"{case}: {results[case]['outcome']} (HTTP {results[case]['status']})")
        save(args.out, "robustness", results)
    print(f"saved to {args.out}")


if __name__ == "__main__":
    main()
