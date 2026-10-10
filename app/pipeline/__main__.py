"""Run the whole pipeline: Bronze -> Silver -> Silver snapshot -> Gold (Spark) -> load Gold -> embed.

Usage:
    python -m app.pipeline run --lang-code <code> --lang-name <Name> --dictionary <csv> --vulgar <file.vulgar>
"""

import argparse
import datetime as dt
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from app.ingestion.run_ingestion import run as run_silver
from app.pipeline.bronze import run_bronze
from app.pipeline.embed import embed_missing
from app.pipeline.gold_spark import run_gold
from app.pipeline.load_gold import load_gold
from app.pipeline.silver_snapshot import export_silver


@dataclass
class Stage:
    name: str
    seconds: float
    details: dict = field(default_factory=dict)


@dataclass
class PipelineReport:
    lang_code: str
    stages: list[Stage] = field(default_factory=list)

    def stage(self, name: str) -> Stage:
        return next(s for s in self.stages if s.name == name)

    def render(self) -> str:
        lines = [f"PipelineReport lang={self.lang_code}", f"  {'stage':<16} {'seconds':>8}  details"]
        for s in self.stages:
            lines.append(f"  {s.name:<16} {s.seconds:>8.2f}  {json.dumps(s.details, default=str, ensure_ascii=False)}")
        lines.append(f"  {'total':<16} {sum(s.seconds for s in self.stages):>8.2f}")
        return "\n".join(lines)


def _timed(report: PipelineReport, name: str, fn, *args, **kwargs):
    started = time.perf_counter()
    result, details = fn(*args, **kwargs)
    report.stages.append(Stage(name, round(time.perf_counter() - started, 2), details))
    print(f"[pipeline] {name} done in {report.stages[-1].seconds:.2f}s", flush=True)
    return result


def run_pipeline(lang_code, lang_name, dictionary, vulgar, data_dir=None, conn_params=None, embedder=None,
                 skip_embed=False, today: dt.date | None = None, spark_master=None) -> PipelineReport:
    data_dir = Path(data_dir or os.environ.get("DATA_DIR", "data"))
    dictionary, vulgar = Path(dictionary), Path(vulgar)
    report = PipelineReport(lang_code)

    def bronze():
        result = run_bronze(lang_code, [dictionary, vulgar], data_dir, today=today)
        return result, {"copied": result.copied, "skipped": result.skipped, "dir": str(result.day_dir) if result.day_dir else None}

    paths = _timed(report, "bronze", bronze).paths

    def silver():
        ingest = run_silver(lang_code, lang_name, paths[dictionary.name], paths[vulgar.name], conn_params=conn_params)
        return ingest, {"counts": ingest.counts, "stale_removed": ingest.stale_removed, "warnings": len(ingest.warnings)}

    _timed(report, "silver", silver)
    _timed(report, "silver_snapshot", lambda: (None, export_silver(lang_code, data_dir, conn_params)))
    _timed(report, "gold", lambda: (None, run_gold(lang_code, data_dir, spark_master)))
    _timed(report, "load_gold", lambda: (None, load_gold(lang_code, data_dir, conn_params)))

    def embed():
        if skip_embed:
            return None, {"skipped": True, "embedded": 0}
        from app.llm.embeddings import get_embedder

        return None, embed_missing(lang_code, embedder or get_embedder(), conn_params=conn_params)

    _timed(report, "embed", embed)
    return report


def main(argv: list[str] | None = None) -> PipelineReport:
    parser = argparse.ArgumentParser(prog="python -m app.pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    run_cmd = sub.add_parser("run", help="run every stage for one language")
    run_cmd.add_argument("--lang-code", required=True)
    run_cmd.add_argument("--lang-name", required=True)
    run_cmd.add_argument("--dictionary", required=True, type=Path)
    run_cmd.add_argument("--vulgar", required=True, type=Path)
    run_cmd.add_argument("--data-dir", type=Path, default=None)
    run_cmd.add_argument("--skip-embed", action="store_true")
    args = parser.parse_args(argv)
    report = run_pipeline(args.lang_code, args.lang_name, args.dictionary, args.vulgar, data_dir=args.data_dir, skip_embed=args.skip_embed)
    print(report.render())
    return report


if __name__ == "__main__":
    main()
