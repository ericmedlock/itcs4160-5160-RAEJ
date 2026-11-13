As the team, we need one predictive model trained and evaluated with Spark ML, with sample predictions, for the Sprint 4 requirement ("train and evaluate one predictive model with Spark ML, using a train/test split and at least one evaluation metric").

**The model:** classify a Yopowi word as noun, verb or adjective from its spelling.

Why it matters for the project: in Yopowi → English, an unknown word's likely part of speech helps the translator. It shows predictive AI supporting the generative layer.

**Context for your coding assistant** (paste this whole story)

* Repo `github.com/ericmedlock/itcs4160-5160-RAEJ`. Work on your own branch (`alec`); Eric keeps it in sync with the latest code, including the SCRUM-107 skeleton, so pull it before you start. Read AGENTS.md (its "Current sprint" section has the Sprint 4 decisions) and follow `DEV-README-SPRINT4.md` to set up.

* **Environment:**

    * Spark 3.5.0 with Java 11 (Temurin) on Python 3.11, with `numpy==1.26.4`, inside the `spark` Docker service from SCRUM-107. The app itself stays on Python 3.14;

    * run your code and tests with `docker compose --profile pipeline run --rm spark ...`;

    * read locations through `input_root()` / `output_root()` in `app/pipeline/spark.py`; don't hard-code paths;

    * local mode; no reads from or writes to Postgres.

* **You own** `app/pipeline/model.py` (`run_model(lang_code, spark) -> dict` of metrics). Don't edit the other pipeline files.

* Input: Gold `pos_features` Parquet at `<output root>/gold/<lang>/pos_features/` (SCRUM-110), about 2,800 rows, with these columns:

    * `lexeme_id`, `spelling`, `ipa`, `spelling_length`, `sense_count`, `source`;

    * `label` (n / v / adj).

    * Until SCRUM-110 lands, build the same columns from `parse_dictionary_source` (`app/ingestion/parse_dictionary.py`) on `data/conlang/YopowiDictionary.csv`, turned into a DataFrame with `spark.createDataFrame`, so you aren't blocked.

**Build (one Spark ML `Pipeline`):**

1. **Features:**

    * split `spelling` into characters (`RegexTokenizer` with `pattern=""`);

    * character bigrams and trigrams (`NGram`);

    * counts (`CountVectorizer` or `HashingTF`);

    * plus `spelling_length`, combined with `VectorAssembler`;

    * label with `StringIndexer`.

2. **Model:** `LogisticRegression` (multiclass).

3. **Train/test split:** `randomSplit([0.8, 0.2], seed=42)`.

4. **Metrics** (`MulticlassClassificationEvaluator`), on the test set:

    * accuracy and weighted F1;

    * the **majority-class baseline** (share of nouns in the test set), so the accuracy can be interpreted;

    * a confusion matrix (counts per true/predicted class).

5. **Sample predictions:** 10 test words with spelling, true label, predicted label and probability.

Write everything (train/test row counts, metrics, baseline, confusion matrix, sample predictions) to `evaluation/results/sprint4/model_results.md` and `model_metrics.json`. Name one or two limitations in the file (e.g. class imbalance: nouns are about 60%).

**Tests** (`tests/test_pipeline_model.py`, `@pytest.mark.spark`, skipped when pyspark or Java is missing):

* on a small hand-made DataFrame, the pipeline trains and returns accuracy between 0 and 1;

* the split is reproducible with the seed;

* the results file is written.

**Acceptance criteria:**

* `python -m app.pipeline run --lang-code yopowi --layers model`, run in the `spark` service, trains, evaluates and writes the results

* Results include train/test counts, accuracy, weighted F1, the baseline, a confusion matrix and 10 sample predictions

* Merged to `main` via PR after one teammate's review

**Out of scope:** tuning, cross-validation, other models, wiring the model into the translator.