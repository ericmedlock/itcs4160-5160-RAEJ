"""Bronze layer of the Spark pipeline (SCRUM-107).

Needs pyspark and Java, so it runs in the spark container:
    docker compose --profile pipeline run --rm spark pytest -m spark
On a host without them the module is skipped.
"""

import shutil

import pytest

pytestmark = pytest.mark.spark

pytest.importorskip("pyspark")
if shutil.which("java") is None:
    pytest.skip("java is not on PATH", allow_module_level=True)

from app.pipeline.bronze import run_bronze  # noqa: E402
from app.pipeline.spark import output_root, spark_session  # noqa: E402

# Data rows (header excluded) in data/conlang/, counted with Python's csv module.
DICTIONARY_ROWS = 3015
SUPPLEMENT_ROWS = 22


@pytest.fixture(scope="module")
def spark():
    session = spark_session("test-bronze")
    yield session
    session.stop()


@pytest.fixture(scope="module")
def bronze(spark, tmp_path_factory):
    out_root = tmp_path_factory.mktemp("spark")
    return out_root, run_bronze("yopowi", spark, out_root=str(out_root))


def test_csv_row_counts(bronze):
    _, counts = bronze
    assert counts["dictionary"] == DICTIONARY_ROWS
    assert counts["supplement"] == SUPPLEMENT_ROWS


def test_no_bom_in_column_names(spark, bronze):
    out_root, _ = bronze
    for source in ("dictionary", "supplement", "vulgar_lines", "conventions"):
        columns = spark.read.parquet(str(out_root / "bronze" / "yopowi" / source)).columns
        assert not any("﻿" in c for c in columns), (source, columns)
    dictionary = spark.read.parquet(str(out_root / "bronze" / "yopowi" / "dictionary"))
    assert dictionary.columns[:4] == ["yopowi", "pronunciation", "part_of_speech", "english"]


def test_vulgar_lines_has_both_sections(spark, bronze):
    out_root, counts = bronze
    lines = spark.read.parquet(str(out_root / "bronze" / "yopowi" / "vulgar_lines"))
    per_section = {row["section"]: row["count"] for row in lines.groupBy("section").count().collect()}
    assert per_section.get("words", 0) > 0
    assert per_section.get("derivedWords", 0) > 0
    assert counts["vulgar_lines"] == sum(per_section.values())


def test_conventions(bronze):
    _, counts = bronze
    assert counts["conventions"] == 4


def test_manifest_written(bronze):
    out_root, _ = bronze
    assert (out_root / "bronze" / "yopowi" / "manifest.json").is_file()


def test_rerun_gives_same_counts(spark, bronze):
    out_root, counts = bronze
    assert run_bronze("yopowi", spark, out_root=str(out_root)) == counts


def test_output_root_from_env(spark, monkeypatch, tmp_path):
    monkeypatch.setenv("SPARK_OUTPUT_ROOT", str(tmp_path))
    counts = run_bronze("yopowi", spark)
    assert counts["dictionary"] == DICTIONARY_ROWS
    assert (tmp_path / "bronze" / "yopowi" / "manifest.json").is_file()


def test_url_roots_not_supported(monkeypatch):
    monkeypatch.setenv("SPARK_OUTPUT_ROOT", "hdfs://hadoop-namenode:9000/raej")
    with pytest.raises(ValueError, match="SPARK_OUTPUT_ROOT"):
        output_root()
