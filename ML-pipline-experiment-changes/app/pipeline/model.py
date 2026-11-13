import json
from pathlib import Path

from pyspark.ml import Pipeline
from pyspark.ml.classification import LogisticRegression
from pyspark.ml.evaluation import MulticlassClassificationEvaluator
from pyspark.ml.feature import (
    CountVectorizer,
    CountVectorizerModel,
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
# The web app scores words with these exported weights (app/services/language_detect.py).
MODEL_DIR = REPO_ROOT / "app" / "services"


def load_word_language(lang_code: str, spark: SparkSession, out_root=None) -> DataFrame:
    """Load Gold word_language Parquet (word, label)."""
    gold_path = output_root(out_root) / "gold" / lang_code / "word_language"
    if not gold_path.exists():
        raise FileNotFoundError(
            f"Gold word_language not found at {gold_path}. "
            "Run the gold layer first, e.g. "
            f"python -m app.pipeline run --lang-code {lang_code} --layers gold"
        )
    return spark.read.parquet(str(gold_path))


def build_word_language_pipeline() -> Pipeline:
    """Character 2/3-gram features + LogisticRegression on column `w` (^word$)."""
    char_tokenizer = RegexTokenizer(
        inputCol="w", outputCol="chars", pattern="", toLowercase=False
    )
    bigrams = NGram(n=2, inputCol="chars", outputCol="bigrams")
    trigrams = NGram(n=3, inputCol="chars", outputCol="trigrams")

    bigram_vec = CountVectorizer(inputCol="bigrams", outputCol="bigram_features", minDF=2)
    trigram_vec = CountVectorizer(inputCol="trigrams", outputCol="trigram_features", minDF=2)

    assembler = VectorAssembler(
        inputCols=["bigram_features", "trigram_features"],
        outputCol="features",
    )
    label_indexer = StringIndexer(
        inputCol="label", outputCol="label_idx", handleInvalid="keep"
    )
    classifier = LogisticRegression(
        featuresCol="features",
        labelCol="label_idx",
        family="multinomial",
        regParam=0.05,
        maxIter=300,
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


# Optional df / results_dir / out_root let tests/test_pipeline_model.py pass a
# small DataFrame or a tmp Gold root and a tmp results dir.
def run_model(
    lang_code: str,
    spark: SparkSession,
    df: DataFrame | None = None,
    results_dir: str | Path | None = None,
    out_root=None,
    model_dir: str | Path | None = None,
) -> dict:
    """Train, evaluate, and write Sprint 4 word-language (Yopowi vs English) artifacts."""
    data = df if df is not None else load_word_language(lang_code, spark, out_root)
    data = data.withColumn("w", F.concat(F.lit("^"), F.col("word"), F.lit("$")))

    train_df, test_df = data.randomSplit([0.8, 0.2], seed=42)
    train_count = train_df.count()
    test_count = test_df.count()

    pipeline = build_word_language_pipeline()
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
    export_weights(model, lang_code, Path(model_dir) if model_dir is not None else MODEL_DIR)

    acc_eval = MulticlassClassificationEvaluator(
        labelCol="label_idx", predictionCol="prediction", metricName="accuracy"
    )
    f1_eval = MulticlassClassificationEvaluator(
        labelCol="label_idx", predictionCol="prediction", metricName="f1"
    )
    accuracy = float(acc_eval.evaluate(predictions))
    weighted_f1 = float(f1_eval.evaluate(predictions))

    label_counts = test_df.groupBy("label").count().collect()
    majority_count = max((r["count"] for r in label_counts), default=0)
    baseline_accuracy = float(majority_count / test_count) if test_count else 0.0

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

    # 5 test words per label, each set sorted by word so reruns are identical.
    sample_rows = [
        row
        for lbl in sorted(indexer_model.labels)
        for row in predictions.where(F.col("label") == lbl)
        .select("word", "label", "predicted_label", "probability")
        .orderBy("word")
        .limit(5)
        .collect()
    ]
    samples = [
        {
            "word": r["word"],
            "true_label": r["label"],
            "predicted_label": r["predicted_label"],
            "probabilities": {
                lbl: round(float(prob), 4)
                for lbl, prob in zip(indexer_model.labels, r["probability"].toArray())
            },
        }
        for r in sample_rows
    ]

    error_rows = (
        predictions.where(F.col("label") != F.col("predicted_label"))
        .select("word", "label", "predicted_label")
        .orderBy("word")
        .limit(10)
        .collect()
    )
    misclassified = [
        {"word": r["word"], "true": r["label"], "predicted": r["predicted_label"]}
        for r in error_rows
    ]

    metrics = {
        "lang_code": lang_code,
        "train_rows": train_count,
        "test_rows": test_count,
        "accuracy": round(accuracy, 4),
        "weighted_f1": round(weighted_f1, 4),
        "majority_baseline": round(baseline_accuracy, 4),
        "confusion_matrix": confusion_matrix,
        "sample_predictions": samples,
        "misclassified": misclassified,
    }

    out_dir = Path(results_dir) if results_dir is not None else RESULTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "model_metrics.json").write_text(
        json.dumps(metrics, indent=2) + "\n", encoding="utf-8"
    )
    _write_markdown_report(out_dir / "model_results.md", metrics)

    return metrics


def export_weights(model, lang_code: str, model_dir: Path) -> Path:
    """Write the fitted weights to <model_dir>/word_language_<lang_code>.json so the web
    app can score words without Spark. Feature i of the assembled vector is the i-th
    n-gram of the bigram vocabulary, then the trigram vocabulary (n-grams are the
    characters of ^word$ joined by spaces, e.g. "^ a", "a b $")."""
    vocab = [gram for stage in model.stages if isinstance(stage, CountVectorizerModel)
             for gram in stage.vocabulary]
    indexer = next(stage for stage in model.stages if isinstance(stage, StringIndexerModel))
    lr = model.stages[-1]
    coefficients = lr.coefficientMatrix.toArray()
    # StringIndexer(handleInvalid="keep") adds a class for unseen labels; keep it so the
    # probabilities match Spark's exactly.
    labels = indexer.labels + ["__unknown"] * (lr.numClasses - len(indexer.labels))
    payload = {
        "lang_code": lang_code,
        "labels": labels,
        "intercepts": [float(b) for b in lr.interceptVector],
        "weights": {gram: [float(row[i]) for row in coefficients] for i, gram in enumerate(vocab)},
    }
    model_dir.mkdir(parents=True, exist_ok=True)
    path = model_dir / f"word_language_{lang_code}.json"
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    return path


def _write_markdown_report(path: Path, metrics: dict) -> None:
    lines = [
        f"# Sprint 4 Word-Language Classifier Results ({metrics['lang_code']})",
        "",
        "Predicts whether a single word is Yopowi or English from its letters",
        "(character 2- and 3-grams of `^word$`, multinomial logistic regression).",
        "",
        "## Dataset & Metrics",
        f"- **Train rows:** {metrics['train_rows']}",
        f"- **Test rows:** {metrics['test_rows']}",
        f"- **Accuracy:** {metrics['accuracy']:.4f}",
        f"- **Weighted F1:** {metrics['weighted_f1']:.4f}",
        f"- **Majority-class baseline:** {metrics['majority_baseline']:.4f}",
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
            "| Word | True | Predicted | Probabilities |",
            "| :--- | :--- | :--- | :--- |",
        ]
    )
    for s in metrics["sample_predictions"]:
        lines.append(
            f"| {s['word']} | {s['true_label']} | {s['predicted_label']} | `{s['probabilities']}` |"
        )

    lines.extend(
        [
            "",
            "## Misclassified Test Words (up to 10)",
            "| Word | True | Predicted |",
            "| :--- | :--- | :--- |",
        ]
    )
    for m in metrics["misclassified"]:
        lines.append(f"| {m['word']} | {m['true']} | {m['predicted']} |")

    lines.extend(
        [
            "",
            "## Project Relevance",
            "1. **Input-language detection:** tells whether input is Yopowi or English, which could choose the translation direction.",
            "2. **Output check:** flags English words left untranslated in the LLM's Yopowi output.",
            "",
            "## Limitations",
            "1. **Single words only:** no sentence context is used.",
            "2. **Shared spellings dropped:** words spelled the same in both languages (e.g. hand, will, chest) were removed from the data, so the model never learns them.",
            "3. **Typical errors:** English words that look Yopowi are the most common mistakes.",
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
