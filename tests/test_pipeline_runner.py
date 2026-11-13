"""Runner record counts (SCRUM-134). No Spark needed: the layer modules are stubbed."""

import importlib
import json
import sys
import types

LAYER_MODULES = {
    "app.pipeline.bronze": "run_bronze",
    "app.pipeline.silver": "run_silver",
    "app.pipeline.gold": "run_gold",
    "app.pipeline.model": "run_model",
}
METRICS = {
    "lang_code": "yopowi", "train_rows": 80, "test_rows": 20, "accuracy": 0.9, "weighted_f1": 0.9,
    "majority_baseline": 0.5, "confusion_matrix": [{"true": "a", "predicted": "a", "count": 20}],
    "sample_predictions": [], "misclassified": [],
}


def test_model_entry_is_train_and_test_rows_only(monkeypatch, tmp_path):
    for name, func in LAYER_MODULES.items():
        monkeypatch.setitem(sys.modules, name, types.SimpleNamespace(**{func: None}))
    spark_stub = types.SimpleNamespace(stop=lambda: None)
    monkeypatch.setitem(sys.modules, "app.pipeline.spark", types.SimpleNamespace(
        REPO_ROOT=tmp_path, spark_session=lambda name: spark_stub))
    monkeypatch.delitem(sys.modules, "app.pipeline.__main__", raising=False)
    runner = importlib.import_module("app.pipeline.__main__")
    monkeypatch.delitem(sys.modules, "app.pipeline.__main__")  # don't leave the stubbed module behind

    record = tmp_path / "record_counts.json"
    monkeypatch.setattr(runner, "RECORD_COUNTS", record)
    monkeypatch.setattr(runner, "LAYERS", {
        "gold": lambda lang, spark: {"word_language": 6465},
        "model": lambda lang, spark: METRICS,
    })
    runner.main(["run", "--lang-code", "yopowi"])

    layers = json.loads(record.read_text(encoding="utf-8"))["layers"]
    assert layers["gold"] == {"word_language": 6465}
    assert layers["model"] == {"train_rows": 80, "test_rows": 20}
    assert all(isinstance(v, int) for v in layers["model"].values())
