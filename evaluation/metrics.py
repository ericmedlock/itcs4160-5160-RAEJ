"""
Metric functions for the SCRUM-113 evaluation (evaluation/run_eval.py).

Pure functions: no database, no LLM. Every comparison first normalizes
both strings the same way: lowercase, strip . , ? ! and collapse spaces.
"""

import re
import statistics
from collections import Counter
from difflib import SequenceMatcher
from itertools import combinations

_PUNCT = re.compile(r"[.,?!]")
UNK = re.compile(r"\[UNK:[^\]]*\]", re.IGNORECASE)

# Characters that only appear in IPA, never in Yopowi spelling
# (prenasalized stops, affricates, stress marks, IPA letters).
IPA_CHARS = set("ᵐⁿᵑʧʦʤʣˈˌʃʒŋɲɾəɛɔæɡ")


def normalize(text: str | None) -> str:
    return " ".join(_PUNCT.sub(" ", (text or "").lower()).split())


def tokens(text: str | None) -> list[str]:
    return normalize(text).split()


def word_f1(output: str | None, gold: str) -> float:
    """F1 over the normalized word multisets of output and gold (0.0 if either is empty)."""
    out, ref = Counter(tokens(output)), Counter(tokens(gold))
    overlap = sum((out & ref).values())
    if not overlap:
        return 0.0
    precision, recall = overlap / sum(out.values()), overlap / sum(ref.values())
    return 2 * precision * recall / (precision + recall)


def exact_match(output: str | None, gold: str) -> bool:
    return bool(normalize(output)) and normalize(output) == normalize(gold)


def order_only_match(output: str | None, gold: str) -> bool:
    """SCRUM-158: the same normalized words as gold (duplicates count) in a different order.

    Not a validity judgement: whether the reordered sentence is grammatical needs a human.
    """
    out = tokens(output)
    return bool(out) and not exact_match(output, gold) and Counter(out) == Counter(tokens(gold))


def order_only_summary(calls: list[tuple[str, bool | None]]) -> dict:
    """From (sentence id, order_only) per call: the count and rate per call, and the
    number of sentences that are order-only in at least one run."""
    count = sum(bool(flag) for _, flag in calls)
    return {"order_only_count": count, "order_only_rate": count / len(calls) if calls else None,
            "order_only_sentences": len({sid for sid, flag in calls if flag})}


def has_ipa(text: str | None) -> bool:
    return any(ch in IPA_CHARS for ch in text or "")


def unk_count(text: str | None) -> int:
    return len(UNK.findall(text or ""))


def missing_person_prefix(output: str | None, gold_words: list[dict], verb_stems: set[str]) -> tuple[int, int]:
    """(missing, person_marked) for one sentence.

    A gold word is person-marked if its rules include VERB.PRESENT.* or
    VERB.PAST.* (person prefix + dictionary verb stem). It is missing its
    prefix if the output does not contain the gold word but does contain a
    bare dictionary verb stem the gold word ends with.
    """
    out = set(tokens(UNK.sub(" ", output or "")))
    missing = marked = 0
    for word in gold_words:
        rules = word.get("rule") or []
        gold = normalize(word.get("yo"))
        if " " in gold or not gold or not any(re.match(r"VERB\.(PRESENT|PAST)\.", r) for r in rules):
            continue
        marked += 1
        if gold in out:
            continue
        if any(o != gold and gold.endswith(o) and o in verb_stems for o in out):
            missing += 1
    return missing, marked


class Vocabulary:
    """Dictionary spellings plus affix spellings, to check that output words exist.

    A word is valid if it is a dictionary word, a pronoun/possessive/particle
    form, or a dictionary word with up to two known prefixes and one known
    suffix (e.g. the person prefix ge- + lub "buy" = gelub).
    """

    MAX_PREFIXES = 2

    def __init__(self, words: set[str], prefixes: set[str] = frozenset(), suffixes: set[str] = frozenset()):
        self.words = {w for w in (normalize(x) for x in words) if w}
        self.prefixes = {p for p in (normalize(x) for x in prefixes) if p}
        self.suffixes = {s for s in (normalize(x) for x in suffixes) if s}

    def _is_stem(self, word: str, prefixes_left: int) -> bool:
        if word in self.words:
            return True
        if prefixes_left and any(
            word.startswith(p) and len(word) > len(p) and self._is_stem(word[len(p):], prefixes_left - 1)
            for p in self.prefixes
        ):
            return True
        return False

    def is_valid(self, word: str) -> bool:
        word = normalize(word)
        if self._is_stem(word, self.MAX_PREFIXES):
            return True
        return any(
            word.endswith(s) and len(word) > len(s) and self._is_stem(word[:-len(s)], self.MAX_PREFIXES)
            for s in self.suffixes
        )

    def validity(self, text: str | None) -> tuple[int, int]:
        """(valid, total) over the output's words; [UNK:...] markers are not counted."""
        words = tokens(UNK.sub(" ", text or ""))
        return sum(self.is_valid(w) for w in words), len(words)


def consistency(outputs_per_sentence: list[list[str | None]]) -> tuple[float | None, float | None]:
    """(share of sentences with identical output in every run, mean pairwise similarity).

    Similarity is difflib's ratio on the normalized strings. None if there
    are fewer than 2 runs.
    """
    rows = [runs for runs in outputs_per_sentence if len(runs) >= 2]
    if not rows:
        return None, None
    identical = sum(len({normalize(o) for o in runs}) == 1 for runs in rows) / len(rows)
    sims = [
        statistics.fmean(SequenceMatcher(None, normalize(a), normalize(b)).ratio() for a, b in combinations(runs, 2))
        for runs in rows
    ]
    return identical, statistics.fmean(sims)


def mean(values) -> float | None:
    values = [v for v in values if v is not None]
    return statistics.fmean(values) if values else None
