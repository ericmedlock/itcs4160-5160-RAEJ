"""Word-order checks on evaluation.run_eval result files (SCRUM-122, SCRUM-86).

For gs-001..gs-025 (data/gold_set.json), per run:
  - possessive (sentences tagged "possessive"): noun-first if the output has
    the gold "noun possessive" word pair for every possessive word in the
    gold sentence; possessor-first if it has one of them reversed; else other
    (a word missing or changed);
  - future (sentences tagged "future"): for each gold "mba verb", the output
    word after mba starts with an allomorph of that verb's VERB.PRESENT.*
    person prefix (kept); else no prefix; "no mba" if the output has fewer
    mba than the gold.
Hyphens inside words are removed first ("ge-lub" = "gelub").

    python -m evaluation.order_check evaluation/results/<tag>.json [...]
"""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv

from app.prompting.render import apply_orthography
from app.services import grammar_service

GOLD = Path(__file__).resolve().parents[1] / "data/gold_set.json"


def tokens(text):
    return re.findall(r"[^\W\d_]+", re.sub(r"(?<=\w)-(?=\w)", "", (text or "").lower()))


def _rules_by_word(sentence):
    return {w["yo"].lower(): w["rule"] for w in sentence["words"]}


def possessive_pairs(sentence):
    """(noun, possessive word) pairs, in the gold sentence's Yopowi word order."""
    words, rules = tokens(sentence["yo"]), _rules_by_word(sentence)
    return [(words[i - 1], w) for i, w in enumerate(words)
            if any(r.startswith(("DET.POSS", "NOUN.POSSESSOR")) for r in rules.get(w, []))]


def future_verbs(sentence):
    """(verb after mba, its VERB.PRESENT.* rule key) pairs in the gold sentence."""
    words, rules = tokens(sentence["yo"]), _rules_by_word(sentence)
    return [(words[i + 1], next(r for r in rules[words[i + 1]] if r.startswith("VERB.PRESENT.")))
            for i, w in enumerate(words[:-1]) if w == "mba"]


def check_call(sentence, output, prefixes):
    """(possessive class or None, future class or None) for one output."""
    out = tokens(output)
    bigrams = set(zip(out, out[1:]))
    poss = fut = None
    if "possessive" in sentence["categories"]:
        pairs = possessive_pairs(sentence)
        poss = ("noun-first" if all(p in bigrams for p in pairs)
                else "poss-first" if any((b, a) in bigrams for a, b in pairs) else "other")
    if "future" in sentence["categories"]:
        after = [out[i + 1] for i, t in enumerate(out[:-1]) if t == "mba"]
        verbs = future_verbs(sentence)
        if len(after) < len(verbs):
            fut = "no mba"
        else:
            kept = all(a == v or any(a.startswith(p) for p in prefixes[r]) for a, (v, r) in zip(after, verbs))
            fut = "kept" if kept else "no prefix"
    return poss, fut


def person_prefixes(lang="yopowi"):
    """VERB.PRESENT.* rule key -> its allomorph spellings, from the database."""
    rules = grammar_service.get_all_rules(lang)
    table = next(r.doc["ipa_to_spelling"] for r in rules if r.kind == "orthography")
    return {r.rule_key: [apply_orthography(a["ipa"], table) for a in r.doc.get("allomorphs", [])]
            for r in rules if r.rule_key.startswith("VERB.PRESENT.")}


def check_file(path, prefixes, gold):
    """Per run: {"possessive": {class: [ids]}, "future": {...}, "fallbacks": [...], "word_f1": mean}."""
    res = json.loads(Path(path).read_text(encoding="utf-8"))
    runs = defaultdict(lambda: {"possessive": defaultdict(list), "future": defaultdict(list),
                                "fallbacks": [], "f1": []})
    for c in res["groups"][0]["calls"]:
        r = runs[c["run"]]
        poss, fut = check_call(gold[c["id"]], c.get("output"), prefixes)
        if poss:
            r["possessive"][poss].append(c["id"])
        if fut:
            r["future"][fut].append(c["id"])
        if c.get("fallback_code"):
            r["fallbacks"].append((c["id"], c["fallback_code"]))
        r["f1"].append(c["word_f1"])
    return res, dict(sorted(runs.items()))


def main(paths):
    load_dotenv()
    prefixes = person_prefixes()
    gold = {s["id"]: s for s in json.loads(GOLD.read_text(encoding="utf-8"))["sentences"][:25]}
    for path in paths:
        res, runs = check_file(path, prefixes, gold)
        s = res["groups"][0]["summary"]
        tokens_in = f"{float(s['tokens_in_mean']):.0f}" if s.get("tokens_in_mean") is not None else "n/a"
        print(f"== {res['tag']}: word F1 {s['word_f1']:.3f}, exact {s['exact_match']:.1%}, "
              f"tokens in (mean) {tokens_in}")
        for n, r in runs.items():
            print(f"  run {n}: word F1 {sum(r['f1']) / len(r['f1']):.3f}, fallbacks {len(r['fallbacks'])}, "
                  f"possessive noun-first {len(r['possessive']['noun-first'])}/11, "
                  f"future kept {len(r['future']['kept'])}/10")
            for name in ("possessive", "future"):
                print(f"    {name}: " + "; ".join(f"{k} {len(v)} {v}" for k, v in sorted(r[name].items())))
        mean = lambda name, k: sum(len(r[name][k]) for r in runs.values()) / len(runs)
        print(f"  mean over {len(runs)} runs: possessive noun-first {mean('possessive', 'noun-first'):.2f}/11, "
              f"future kept {mean('future', 'kept'):.2f}/10")


if __name__ == "__main__":
    main(sys.argv[1:])
