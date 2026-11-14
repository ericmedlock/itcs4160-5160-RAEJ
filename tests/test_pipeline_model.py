"""Spark ML word-language classifier, Yopowi vs English (SCRUM-134).

Needs pyspark and Java, so it runs in the spark container:
    docker compose --profile pipeline run --rm spark pytest -m spark
On a host without them the module is skipped.
"""

import json
import shutil

import pytest

pytestmark = pytest.mark.spark

pytest.importorskip("pyspark")
if shutil.which("java") is None:
    pytest.skip("java is not on PATH", allow_module_level=True)

from app.pipeline.gold import run_gold  # noqa: E402
from app.pipeline.model import run_model  # noqa: E402
from app.pipeline.silver import run_silver  # noqa: E402
from app.pipeline.spark import spark_session  # noqa: E402
from app.services import language_detect  # noqa: E402

METRIC_KEYS = {
    "lang_code", "train_rows", "test_rows", "accuracy", "weighted_f1", "majority_baseline",
    "confusion_matrix", "sample_predictions", "misclassified",
}

ENGLISH = [
    "the", "this", "that", "with", "which", "where", "thought", "through", "strength", "night",
    "light", "right", "school", "street", "church", "should", "would", "could", "knight", "watch",
    "catch", "bridge", "judge", "thick", "check", "wrong", "write", "known", "laugh", "rough",
]
YOPOWI_LIKE = [
    "yopowi", "pawoti", "wiyopa", "tipawo", "powiya", "yawipo", "wopayi", "piwoya", "towipa", "yipowa",
    "mawipo", "pomawi", "wimapo", "nopawi", "yonapi", "kawipo", "pokawi", "wikopa", "yopawe", "pewiyo",
    "tawiye", "yetawi", "wiyeta", "pawiye", "yopeti", "tipewo", "wopeti", "nawipe", "penawi", "yowipe",
]


@pytest.fixture(scope="module")
def spark():
    session = spark_session("test-model")
    yield session
    session.stop()


def test_run_model_on_small_dataframe(spark, tmp_path):
    rows = [(w, "english") for w in ENGLISH] + [(w, "yopowi") for w in YOPOWI_LIKE]
    df = spark.createDataFrame(rows, ["word", "label"])
    metrics = run_model("yopowi", spark, df=df, results_dir=tmp_path, model_dir=tmp_path)

    assert METRIC_KEYS <= set(metrics)
    assert 0.0 <= metrics["accuracy"] <= 1.0
    saved = json.loads((tmp_path / "model_metrics.json").read_text(encoding="utf-8"))
    assert METRIC_KEYS <= set(saved)
    assert sum(row["count"] for row in metrics["confusion_matrix"]) == metrics["test_rows"]
    assert metrics["train_rows"] + metrics["test_rows"] == len(rows)
    assert len(metrics["misclassified"]) <= 10
    report = (tmp_path / "model_results.md").read_text(encoding="utf-8")
    assert "Word-Language Classifier" in report
    assert "## Limitations" in report
    assert (tmp_path / "word_language_yopowi.json").is_file()


@pytest.fixture(scope="module")
def pipeline(spark, tmp_path_factory):
    out_root = tmp_path_factory.mktemp("spark")
    results_dir = tmp_path_factory.mktemp("results")
    run_silver("yopowi", spark, out_root=str(out_root))
    counts = run_gold("yopowi", spark, out_root=str(out_root))
    metrics = run_model("yopowi", spark, results_dir=results_dir, out_root=str(out_root), model_dir=results_dir)
    return out_root, results_dir, counts, metrics


def test_word_language_table(spark, pipeline):
    out_root, _, counts, _ = pipeline
    words = spark.read.parquet(str(out_root / "gold" / "yopowi" / "word_language"))
    assert words.columns == ["word", "label"]
    assert {r["label"] for r in words.select("label").distinct().collect()} == {"yopowi", "english"}
    assert words.where("word IS NULL OR label IS NULL").count() == 0
    assert words.select("word").distinct().count() == words.count()  # no word under both labels
    assert 6000 <= words.count() <= 7000
    assert counts["word_language"] == words.count()


def test_model_beats_baseline(pipeline):
    _, _, counts, metrics = pipeline
    assert metrics["accuracy"] >= 0.95
    assert metrics["accuracy"] >= metrics["majority_baseline"] + 0.2
    assert metrics["train_rows"] + metrics["test_rows"] == counts["word_language"]


def test_rerun_gives_same_metrics(spark, pipeline, tmp_path):
    out_root, _, _, metrics = pipeline
    again = run_model("yopowi", spark, results_dir=tmp_path, out_root=str(out_root), model_dir=tmp_path)
    assert again == metrics


def test_exported_weights_match_spark_probabilities(pipeline):
    _, results_dir, _, metrics = pipeline
    model = language_detect.load_model("yopowi", results_dir)
    assert len(metrics["sample_predictions"]) == 10
    for sample in metrics["sample_predictions"]:
        p = language_detect.word_probabilities(sample["word"], model)
        for label, spark_p in sample["probabilities"].items():
            assert p[label] == pytest.approx(spark_p, abs=1e-4), (sample["word"], label)
