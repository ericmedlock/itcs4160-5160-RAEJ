"""
Bronze layer (SCRUM-107): the raw source files as Parquet, unparsed.

    <out_root>/bronze/<lang_code>/<source>/   Parquet, mode overwrite
    <out_root>/bronze/<lang_code>/manifest.json

Sources (from the input root, default data/conlang/; see app.pipeline.spark):
  dictionary, supplement  the CSVs, every column a string, names in snake_case
  vulgar_lines            one row per non-empty line of words.value and
                          derivedWords.value in the .vulgar JSON export:
                          section, line_no, raw_line (splitting is Silver's job)
  conventions             one row per item of "conventions", fields as they are
Every row also gets _source_file and _ingested_at (UTC, the same for the whole run).
"""

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from app.pipeline.spark import input_root, output_root

SOURCES = {
    "yopowi": {
        "dictionary": "YopowiDictionary.csv",
        "supplement": "YopowiSupplement.csv",
        "vulgar_lines": "Yopowi.vulgar",
        "conventions": "yopowi_conventions.json",
    },
}

VULGAR_SECTIONS = ("words", "derivedWords")


def snake_case(name: str) -> str:
    """'\\ufeffPart of speech' -> 'part_of_speech' (a UTF-8 BOM is dropped)."""
    return re.sub(r"[^0-9a-z]+", "_", name.replace("﻿", "").strip().lower()).strip("_")


def read_csv(spark: SparkSession, path: Path) -> DataFrame:
    df = (
        spark.read.option("header", True)
        .option("inferSchema", False)
        .option("encoding", "UTF-8")
        .option("escape", '"')
        .csv(str(path))
    )
    return df.toDF(*[snake_case(c) for c in df.columns])


def read_vulgar_lines(spark: SparkSession, path: Path) -> DataFrame:
    raw = spark.read.option("multiLine", True).json(str(path))
    sections = [
        raw.select(F.posexplode(F.split(F.col(f"{section}.value"), "\n")).alias("pos", "raw_line"))
        .select(F.lit(section).alias("section"), (F.col("pos") + 1).alias("line_no"), "raw_line")
        for section in VULGAR_SECTIONS
    ]
    lines = sections[0].unionByName(sections[1])
    return lines.where(F.trim("raw_line") != "")


def read_conventions(spark: SparkSession, path: Path) -> DataFrame:
    raw = spark.read.option("multiLine", True).json(str(path))
    return raw.select(F.explode("conventions").alias("c")).select("c.*")


READERS = {
    "dictionary": read_csv,
    "supplement": read_csv,
    "vulgar_lines": read_vulgar_lines,
    "conventions": read_conventions,
}


def run_bronze(lang_code, spark, out_root=None, in_root=None) -> dict[str, int]:
    """Write every source of `lang_code` to Bronze; returns source name -> rows written.

    out_root / in_root default to SPARK_OUTPUT_ROOT / SPARK_INPUT_ROOT, else
    data/spark and data/conlang.
    """
    files = SOURCES[lang_code]
    in_dir = input_root(in_root)
    out_dir = output_root(out_root) / "bronze" / lang_code
    ingested_at = datetime.now(timezone.utc)
    counts, manifest = {}, {"lang_code": lang_code, "ingested_at": ingested_at.isoformat(), "sources": {}}

    for source, file_name in files.items():
        started = time.monotonic()
        path = in_dir / file_name
        df = READERS[source](spark, path).withColumns(
            {"_source_file": F.lit(file_name), "_ingested_at": F.lit(ingested_at)}
        )
        target = out_dir / source
        df.write.mode("overwrite").parquet(str(target))
        rows = spark.read.parquet(str(target)).count()
        counts[source] = rows
        manifest["sources"][source] = {
            "file": file_name,
            "file_bytes": path.stat().st_size,
            "rows": rows,
            "load_seconds": round(time.monotonic() - started, 2),
        }

    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return counts
