"""Gold layer and Spark SQL queries of the Spark pipeline (SCRUM-110).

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

from app.pipeline.gold import read_silver, run_gold  # noqa: E402
from app.pipeline.spark import spark_session  # noqa: E402
from app.pipeline.sql_queries import QUERIES, run_sql_queries  # noqa: E402


@pytest.fixture(scope="module")
def spark():
    session = spark_session("test-gold")
    yield session
    session.stop()


@pytest.fixture(scope="module")
def gold(spark, tmp_path_factory):
    out_root = tmp_path_factory.mktemp("spark")
    return out_root, run_gold("yopowi", spark, out_root=str(out_root))


def read_gold(spark, out_root, table):
    return spark.read.parquet(str(out_root / "gold" / "yopowi" / table))


def test_counts_returned_for_both_tables(gold):
    _, counts = gold
    assert set(counts) == {"pos_features", "lexicon_stats", "word_language"}
    assert 2500 < counts["pos_features"] < 3100  # about 2,800 nouns, verbs and adjectives


def test_pos_features_only_n_v_adj_and_no_null_labels(spark, gold):
    out_root, _ = gold
    features = read_gold(spark, out_root, "pos_features")
    assert features.columns == ["lexeme_id", "spelling", "ipa", "spelling_length", "sense_count", "source", "label"]
    assert {row["label"] for row in features.select("label").distinct().collect()} == {"n", "v", "adj"}
    assert features.where("label IS NULL").count() == 0
    assert features.where("sense_count < 1").count() == 0
    assert features.select("lexeme_id").distinct().count() == features.count()  # one row per lexeme


def test_lexicon_stats_totals_equal_silver_counts(spark, gold):
    out_root, _ = gold
    silver = read_silver(spark, "yopowi", out_root=str(out_root))
    stats = read_gold(spark, out_root, "lexicon_stats")
    words, meanings = stats.selectExpr("sum(words)", "sum(meanings)").first()
    assert words == silver["lexeme"].count()
    assert meanings == silver["sense"].count()


def test_pos_features_matches_lexicon_stats(spark, gold):
    out_root, _ = gold
    features = read_gold(spark, out_root, "pos_features")
    stats = {row["pos_code"]: row["words"] for row in read_gold(spark, out_root, "lexicon_stats").collect()}
    per_label = {row["label"]: row["count"] for row in features.groupBy("label").count().collect()}
    assert per_label == {pos: stats[pos] for pos in ("n", "v", "adj")}


def test_rerun_gives_same_counts(spark, gold):
    out_root, counts = gold
    assert run_gold("yopowi", spark, out_root=str(out_root)) == counts


def test_each_sql_query_returns_rows(spark, gold, tmp_path):
    out_root, _ = gold
    md = tmp_path / "spark_sql.md"
    results = run_sql_queries("yopowi", spark, out_root=str(out_root), md_path=md)
    assert len(results) == len(QUERIES) == 3
    for r in results:
        assert r["rows"], r["question"]
    text = md.read_text(encoding="utf-8")
    assert text.count("```sql") == 3
    for question, _ in QUERIES:
        assert question in text


def test_sql_queries_need_gold(spark, tmp_path):
    with pytest.raises(FileNotFoundError, match="gold"):
        run_sql_queries("yopowi", spark, out_root=str(tmp_path), md_path=tmp_path / "x.md")


def test_run_gold_returns_word_language_count(gold):
    _, counts = gold
    assert counts["word_language"] > 0
