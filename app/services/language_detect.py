"""
Word-language detection (SCRUM-134 experiment): is each word English or `lang`?

Scores with the logistic-regression weights that the Spark pipeline exports
(app/pipeline/model.py, model layer) to word_language_<lang>.json next to this
file. No Spark here: the features are counts of the character 2- and 3-grams
of ^word$, as in training, and the probabilities are the softmax of the
weighted sums. Trained on single words only; a sentence is the average of its
words.
"""

import json
import math
import re
from pathlib import Path

MODEL_DIR = Path(__file__).resolve().parent
WORD = re.compile("[a-z]+")  # training kept only a-z words


def load_model(lang: str, model_dir: Path | None = None) -> dict:
    path = Path(model_dir or MODEL_DIR) / f"word_language_{lang}.json"
    if not path.is_file():
        raise FileNotFoundError(f"No word-language model at {path.name}: run the Spark pipeline's model layer")
    return json.loads(path.read_text(encoding="utf-8"))


def ngrams(word: str) -> list[str]:
    chars = ["^", *word, "$"]
    return [" ".join(chars[i:i + n]) for n in (2, 3) for i in range(len(chars) - n + 1)]


def word_probabilities(word: str, model: dict) -> dict[str, float]:
    scores = list(model["intercepts"])
    for gram in ngrams(word):
        for k, weight in enumerate(model["weights"].get(gram, ())):
            scores[k] += weight
    top = max(scores)
    exps = [math.exp(s - top) for s in scores]
    total = sum(exps)
    return {label: e / total for label, e in zip(model["labels"], exps)}


def detect(text: str, lang: str, model_dir: Path | None = None) -> dict:
    """language: "english", `lang`'s label, or None if `text` has no a-z words;
    p_english: the average over the words; words: each word with its label."""
    model = load_model(lang, model_dir)
    target = next(label for label in model["labels"] if label not in ("english", "__unknown"))
    words, p_words = [], []
    for word in WORD.findall(text.lower()):
        p = word_probabilities(word, model)
        p_words.append(p["english"])
        words.append({
            "word": word,
            "label": "english" if p["english"] >= p[target] else target,
            "p_english": round(p["english"], 4),
        })
    if not words:
        return {"language": None, "p_english": None, "words": []}
    p_english = sum(p_words) / len(p_words)
    return {
        "language": "english" if p_english >= 0.5 else target,
        "p_english": round(p_english, 4),
        "words": words,
    }
