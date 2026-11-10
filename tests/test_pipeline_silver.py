"""Silver layer of the Spark pipeline (SCRUM-109).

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

from app.pipeline.silver import RAW_SENSE, clean_senses, run_silver  # noqa: E402
from app.pipeline.spark import spark_session  # noqa: E402

# The counts of a freshly loaded Postgres database (Sprint 2/3 loader).
EXPECTED = {
    "lexeme": 3037,
    "sense": 4424,
    "derivation": 347,
    "derivation_part": 654,
    "grammar_rule": 72,
}
SUPPLEMENT_LEXEMES = 22


@pytest.fixture(scope="module")
def spark():
    session = spark_session("test-silver")
    yield session
    session.stop()


@pytest.fixture(scope="module")
def silver(spark, tmp_path_factory):
    out_root = tmp_path_factory.mktemp("spark")
    return out_root, run_silver("yopowi", spark, out_root=str(out_root))


def test_row_counts(spark, silver):
    out_root, counts = silver
    assert counts == EXPECTED
    lexeme = spark.read.parquet(str(out_root / "silver" / "yopowi" / "lexeme"))
    assert lexeme.where("source = 'supplement'").count() == SUPPLEMENT_LEXEMES


def test_rerun_gives_same_counts(spark, silver):
    out_root, counts = silver
    assert run_silver("yopowi", spark, out_root=str(out_root)) == counts


def test_empty_gloss_dropped(spark):
    rows = [
        (1, 1, "water", " Water ", None),
        (1, 2, "", "", None),
        (1, 3, "   ", "", None),
        (2, 1, None, "", None),
    ]
    cleaned = clean_senses(spark.createDataFrame(rows, RAW_SENSE)).collect()
    assert [(r["gloss"], r["gloss_norm"]) for r in cleaned] == [("water", "water")]
