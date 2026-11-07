"""Shared pipeline settings: the SparkSession and the data roots.

Read from the environment (the spark service loads .env):
  SPARK_MASTER       default local[*] (the only tested setting)
  SPARK_INPUT_ROOT   default data/conlang  (source files)
  SPARK_OUTPUT_ROOT  default data/spark    (bronze/, silver/, gold/ go under it)
A relative root is relative to the repo root. hdfs:// and other URL roots
aren't supported yet.
"""

import os
from pathlib import Path

from pyspark.sql import SparkSession

REPO_ROOT = Path(__file__).resolve().parents[2]


def spark_session(app_name: str) -> SparkSession:
    spark = (
        SparkSession.builder.appName(app_name)
        .master(os.getenv("SPARK_MASTER") or "local[*]")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "4")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    return spark


def _root(value: str | None, env_var: str, default: str) -> Path:
    value = value or os.getenv(env_var) or default
    if "://" in value:
        raise ValueError(f"{env_var}: URL roots such as hdfs:// aren't supported yet ({value})")
    return REPO_ROOT / value  # an absolute value replaces REPO_ROOT


def input_root(value: str | None = None) -> Path:
    """`value`, else SPARK_INPUT_ROOT, else data/conlang."""
    return _root(value, "SPARK_INPUT_ROOT", "data/conlang")


def output_root(value: str | None = None) -> Path:
    """`value`, else SPARK_OUTPUT_ROOT, else data/spark."""
    return _root(value, "SPARK_OUTPUT_ROOT", "data/spark")
