"""Round-trip similarity, shared by the web UI and the evaluation harness."""

from rapidfuzz import fuzz

from app.nlp.lemmatizer import LemmaNormalizer

ARTICLES = {"a", "an", "the"}
_nlp = LemmaNormalizer().nlp
# Typographic quotes -> ASCII, so "teacher’s" and "teacher's" tokenize the same.
_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u02bc": "'", "\u201c": '"', "\u201d": '"'})


def normalize_for_rt(text: str) -> list[str]:
    """Lowercase spaCy lemmas without punctuation or articles."""
    return [t.lemma_.lower() for t in _nlp((text or "").translate(_QUOTES)) if not (t.is_punct or t.is_space) and t.lemma_.lower() not in ARTICLES]


def rt_score(original: str, back: str) -> float:
    a, b = normalize_for_rt(original), normalize_for_rt(back)
    if not a or not b:
        return 0.0
    return round(fuzz.token_sort_ratio(" ".join(a), " ".join(b)) / 100, 4)


def lemma_f1(original: str, back: str) -> float:
    a, b = set(normalize_for_rt(original)), set(normalize_for_rt(back))
    overlap = len(a & b)
    if not a or not b or not overlap:
        return 0.0
    precision, recall = overlap / len(b), overlap / len(a)
    return 2 * precision * recall / (precision + recall)


def round_trip_score(direction: str, source: str, back: str) -> float:
    """English source: lemma-normalized fuzzy score. Target-language source: fuzzy score on lowercase words."""
    if direction == "en_to_target":
        return rt_score(source, back)
    a, b = " ".join(source.lower().split()), " ".join(back.lower().split())
    return round(fuzz.token_sort_ratio(a, b) / 100, 4) if a and b else 0.0
