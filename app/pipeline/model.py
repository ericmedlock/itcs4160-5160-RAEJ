import json
from pathlib import Path

from pyspark.ml import Pipeline
from pyspark.ml.classification import LogisticRegression
from pyspark.ml.evaluation import MulticlassClassificationEvaluator
from pyspark.ml.feature import (
    CountVectorizer,
    IndexToString,
    NGram,
    RegexTokenizer,
    StringIndexer,
    StringIndexerModel,
    VectorAssembler,
)
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from app.pipeline.spark import REPO_ROOT, output_root

RESULTS_DIR = REPO_ROOT / "evaluation" / "results" / "sprint4"


def load_pos_features(lang_code: str, spark: SparkSession) -> DataFrame:
    """Load Gold pos_features Parquet written by SCRUM-110."""
    gold_path = output_root() / "gold" / lang_code / "pos_features"
    if not gold_path.exists():
        raise FileNotFoundError(
            f"Gold pos_features not found at {gold_path}. "
            "Run the gold layer first, e.g. "
            f"python -m app.pipeline run --lang-code {lang_code} --layers gold"
        )
    return spark.read.parquet(str(gold_path))


def build_pos_pipeline() -> Pipeline:
    """Build the Spark ML feature + multiclass LogisticRegression pipeline."""
    char_tokenizer = RegexTokenizer(
        inputCol="spelling", outputCol="chars", pattern=""
    )
    bigrams = NGram(n=2, inputCol="chars", outputCol="bigrams")
    trigrams = NGram(n=3, inputCol="chars", outputCol="trigrams")

    bigram_vec = CountVectorizer(inputCol="bigrams", outputCol="bigram_features")
    trigram_vec = CountVectorizer(inputCol="trigrams", outputCol="trigram_features")

    assembler = VectorAssembler(
        inputCols=["bigram_features", "trigram_features", "spelling_length"],
        outputCol="features",
    )
    label_indexer = StringIndexer(
        inputCol="label", outputCol="label_idx", handleInvalid="keep"
    )
    classifier = LogisticRegression(
        featuresCol="features",
        labelCol="label_idx",
        family="multinomial",
    )

    return Pipeline(
        stages=[
            char_tokenizer,
            bigrams,
            trigrams,
            bigram_vec,
            trigram_vec,
            assembler,
            label_indexer,
            classifier,
        ]
    )


# Optional df / results_dir let tests/test_pipeline_model.py pass a small
# DataFrame and a tmp_path without Gold parquet on disk.
def run_model(
    lang_code: str,
    spark: SparkSession,
    df: DataFrame | None = None,
    results_dir: str | Path | None = None,
) -> dict:
    """Train, evaluate, and write Sprint 4 POS classification artifacts."""
    data = df if df is not None else load_pos_features(lang_code, spark)
    data = data.filter(F.col("label").isin("n", "v", "adj"))

    train_df, test_df = data.randomSplit([0.8, 0.2], seed=42)
    train_count = train_df.count()
    test_count = test_df.count()

    pipeline = build_pos_pipeline()
    model = pipeline.fit(train_df)

    indexer_model = next(
        stage for stage in model.stages if isinstance(stage, StringIndexerModel)
    )
    idx_to_label = IndexToString(
        inputCol="prediction",
        outputCol="predicted_label",
        labels=indexer_model.labels,
    )
    predictions = idx_to_label.transform(model.transform(test_df))

    acc_eval = MulticlassClassificationEvaluator(
        labelCol="label_idx", predictionCol="prediction", metricName="accuracy"
    )
    f1_eval = MulticlassClassificationEvaluator(
        labelCol="label_idx", predictionCol="prediction", metricName="f1"
    )
    accuracy = float(acc_eval.evaluate(predictions))
    weighted_f1 = float(f1_eval.evaluate(predictions))

    noun_count = test_df.filter(F.col("label") == "n").count()
    baseline_accuracy = float(noun_count / test_count) if test_count else 0.0

    cm_rows = (
        predictions.groupBy("label", "predicted_label")
        .count()
        .orderBy("label", "predicted_label")
        .collect()
    )
    confusion_matrix = [
        {"true": r["label"], "predicted": r["predicted_label"], "count": r["count"]}
        for r in cm_rows
    ]

    sample_rows = (
        predictions.select("spelling", "label", "predicted_label", "probability")
        .limit(10)
        .collect()
    )
    samples = [
        {
            "spelling": r["spelling"],
            "true_label": r["label"],
            "predicted_label": r["predicted_label"],
            "probabilities": {
                lbl: round(float(prob), 4)
                for lbl, prob in zip(indexer_model.labels, r["probability"].toArray())
            },
        }
        for r in sample_rows
    ]

    metrics = {
        "lang_code": lang_code,
        "train_rows": train_count,
        "test_rows": test_count,
        "accuracy": round(accuracy, 4),
        "weighted_f1": round(weighted_f1, 4),
        "majority_baseline_noun_share": round(baseline_accuracy, 4),
        "confusion_matrix": confusion_matrix,
        "sample_predictions": samples,
    }

    out_dir = Path(results_dir) if results_dir is not None else RESULTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "model_metrics.json").write_text(
        json.dumps(metrics, indent=2) + "\n", encoding="utf-8"
    )
    _write_markdown_report(out_dir / "model_results.md", metrics)

    return metrics


def _write_markdown_report(path: Path, metrics: dict) -> None:
    lines = [
        f"# Sprint 4 POS Classifier Results ({metrics['lang_code']})",
        "",
        "## Dataset & Metrics",
        f"- **Train rows:** {metrics['train_rows']}",
        f"- **Test rows:** {metrics['test_rows']}",
        f"- **Accuracy:** {metrics['accuracy']:.4f}",
        f"- **Weighted F1:** {metrics['weighted_f1']:.4f}",
        f"- **Majority-class baseline (nouns):** {metrics['majority_baseline_noun_share']:.4f}",
        "",
        "## Confusion Matrix",
        "| True | Predicted | Count |",
        "| :--- | :--- | ---: |",
    ]
    for row in metrics["confusion_matrix"]:
        lines.append(f"| {row['true']} | {row['predicted']} | {row['count']} |")

    lines.extend(
        [
            "",
            "## Sample Predictions (10 Test Words)",
            "| Spelling | True | Predicted | Probabilities |",
            "| :--- | :--- | :--- | :--- |",
        ]
    )
    for s in metrics["sample_predictions"]:
        lines.append(
            f"| {s['spelling']} | {s['true_label']} | {s['predicted_label']} | `{s['probabilities']}` |"
        )

    lines.extend(
        [
            "",
            "## Limitations",
            "1. **Class imbalance:** Nouns make up roughly 60% of the dictionary, biasing predictions toward the majority class.",
            "2. **Uninflected training data:** The model trains on dictionary lemmas rather than inflected surface forms, so it cannot yet leverage Yopowi's verbal or nominal inflectional prefixes.",
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
