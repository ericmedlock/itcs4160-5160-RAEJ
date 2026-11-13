"""
Spark pipeline runner (SCRUM-107).

    python -m app.pipeline run --lang-code yopowi [--layers bronze,silver,gold,model]

Runs the chosen layers in pipeline order (default: all four), prints a
layer / dataset / rows table and writes
evaluation/results/sprint4/record_counts.json.
"""

import argparse
import json
from datetime import datetime, timezone

from app.pipeline.bronze import run_bronze
from app.pipeline.gold import run_gold
from app.pipeline.model import run_model
from app.pipeline.silver import run_silver
from app.pipeline.spark import REPO_ROOT, spark_session

LAYERS = {"bronze": run_bronze, "silver": run_silver, "gold": run_gold, "model": run_model}
RECORD_COUNTS = REPO_ROOT / "evaluation" / "results" / "sprint4" / "record_counts.json"


def parse_layers(text: str) -> list[str]:
    chosen = {name.strip() for name in text.split(",") if name.strip()}
    unknown = chosen - LAYERS.keys()
    if unknown:
        raise argparse.ArgumentTypeError(f"unknown layer(s): {', '.join(sorted(unknown))}")
    return [name for name in LAYERS if name in chosen]


def recorded_counts(counts: dict[str, dict]) -> dict[str, dict[str, int]]:
    """Row counts per layer; the model layer returns metrics, so keep only its train/test rows."""
    return {
        layer: {k: result[k] for k in ("train_rows", "test_rows")} if layer == "model" else result
        for layer, result in counts.items()
    }


def print_table(counts: dict[str, dict[str, int]]) -> None:
    rows = []
    for layer, datasets in counts.items():
        rows += [(layer, dataset, str(n)) for dataset, n in datasets.items()] or [(layer, "(none)", "-")]
    header = ("layer", "dataset", "rows")
    widths = [max(len(r[i]) for r in [header, *rows]) for i in range(3)]
    for row in [header, tuple("-" * w for w in widths), *rows]:
        print(f"{row[0]:<{widths[0]}}  {row[1]:<{widths[1]}}  {row[2]:>{widths[2]}}")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.pipeline")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="run pipeline layers")
    run.add_argument("--lang-code", required=True)
    run.add_argument("--layers", type=parse_layers, default=list(LAYERS))
    args = parser.parse_args(argv)

    run_at = datetime.now(timezone.utc).isoformat()
    spark = spark_session(f"raej-pipeline-{args.lang_code}")
    try:
        counts = recorded_counts({layer: LAYERS[layer](args.lang_code, spark) for layer in args.layers})
    finally:
        spark.stop()

    print_table(counts)
    RECORD_COUNTS.parent.mkdir(parents=True, exist_ok=True)
    RECORD_COUNTS.write_text(
        json.dumps({"lang_code": args.lang_code, "run_at": run_at, "layers": counts}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"\nWrote {RECORD_COUNTS.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
