"""Build a draft gold-standard sample (SCRUM-93 format) from the Yopowi files.

Every stem is looked up in YopowiDictionary.csv (the build fails if a stem or
its gloss is missing), and every affix is applied with the allomorph rules in
YopowiGrammar.html. Usage: python3 build_gold.py <YopowiDictionary.csv> <out.json>
"""
import csv
import json
import sys

DICT_PATH, OUT_PATH = sys.argv[1], sys.argv[2]
ROWS = list(csv.DictReader(open(DICT_PATH, encoding="utf-8-sig")))
VOWELS = set("aeiou")  # spelling; 'y' is the consonant /j/


def entry(yo, sense, pos=None):
    """Return the full English of the dictionary row for `yo` that has `sense`."""
    hits = [r for r in ROWS if r["Yopowi"] == yo
            and (pos is None or r["Part of speech"] == pos)
            and sense.lower() in [s.strip().lower() for s in r["English"].split(";")]]
    if len(hits) != 1:
        raise SystemExit(f"lookup failed: {yo!r} / {sense!r} / {pos!r} -> {len(hits)} rows")
    return hits[0]["English"]


def pre(if_vowel, other):
    return lambda s: (if_vowel if s[0] in VOWELS else other) + s


def suf(if_vowel, other):
    return lambda s: s + (if_vowel if s[-1] in VOWELS else other)


# Allomorphs from YopowiGrammar.html, in spelling (IPA -> spelling per its spelling rules).
AFFIX = {
    "VERB.PRESENT.1SG": pre("cha", "cha"),
    "VERB.PRESENT.2SG": pre("ts", "tse"),
    "VERB.PRESENT.3SG": pre("ge", "ge"),
    "VERB.PRESENT.1PL": pre("i", "i"),
    "VERB.PRESENT.2PL": pre("ch", "che"),
    "VERB.PRESENT.3PL": pre("n", "na"),
    "VERB.PAST.1SG": pre("nd", "ndi"),
    "VERB.PAST.2SG": pre("tsu", "tsu"),
    "VERB.PAST.3SG": pre("h", "he"),
    "VERB.PAST.1PL": pre("nge", "nge"),
    "VERB.PAST.2PL": pre("itk", "itki"),
    "VERB.PAST.3PL": pre("w", "wu"),
    "VERB.IMPERATIVE": pre("e", "e"),
    "VERB.QUESTION": pre("nda", "nda"),
    "NOUN.PLURAL": pre("otn", "otna"),
    "NOUN.POSSESSIVE": pre("we", "we"),
    "ADJ.COMPARATIVE": pre("h", "hi"),
    "ADJ.SUPERLATIVE": pre("n", "ni"),
    "DER.DOER": suf("lch", "ulch"),
}
NO_FORM_CHANGE = {"PRON.SET", "POSS.DET.SET", "VERB.FUTURE", "VERB.PROGRESSIVE", "CONV.POSS.ORDER"}


def w(en, stem, sense=None, pos=None, rules=(), gloss=None):
    """One word: dictionary stem + rules applied in order."""
    g = gloss if gloss is not None else entry(stem, sense or en.lower(), pos)
    form = stem
    for r in rules:
        if r in AFFIX:
            form = AFFIX[r](form)
        elif r not in NO_FORM_CHANGE:
            raise SystemExit(f"unknown rule {r}")
    return {"en": en, "yo": form, "gloss": g, "rule": list(rules)}


def particle(en, yo, rule):
    return {"en": en, "yo": yo, "gloss": "", "rule": [rule]}


PRON = ["PRON.SET"]
POSS = ["POSS.DET.SET", "CONV.POSS.ORDER"]

SENTENCES = [
    ("I eat bread.", [w("I", "kid", rules=PRON), w("eat", "khipkhe", rules=["VERB.PRESENT.1SG"]), w("bread", "ngahki")],
     ["present", "1sg", "hub-word-avoided"], "eat: specific khipkhe used, not hub word kult."),
    ("I ate the bread.", [w("I", "kid", rules=PRON), w("ate", "khipkhe", "eat", rules=["VERB.PAST.1SG"]), w("bread", "ngahki")],
     ["past", "1sg", "no-articles"], ""),
    ("You drink water.", [w("You", "lus", "you", "pron.", rules=PRON), w("drink", "gakhku", pos="v.", rules=["VERB.PRESENT.2SG"]), w("water", "yald")],
     ["present", "2sg", "collision"], "lus = 'you' and also the verb 'give'."),
    ("You saw the dog.", [w("You", "lus", "you", "pron.", rules=PRON), w("saw", "gegch", "see", rules=["VERB.PAST.2SG"]), w("dog", "nohisu")],
     ["past", "2sg", "hub-word"], "gegch is a hub word (see; understand; read; ...)."),
    ("She reads a book.", [w("She", "kankh", rules=PRON), w("reads", "nang", "read", rules=["VERB.PRESENT.3SG"]), w("book", "tsisk", pos="n.")],
     ["present", "3sg", "polysemy"], "read: specific nang used over hub word gegch."),
    ("She gave the dog a bone.", [w("She", "kankh", rules=PRON), w("gave", "lus", "give", "v.", rules=["VERB.PAST.3SG"]), w("dog", "nohisu"), w("bone", "kulbokhki")],
     ["past", "3sg", "s-v-io-o"], "Grammar's own word-order example."),
    ("We sleep in the house.", [w("We", "ni", rules=PRON), w("sleep", "oche", pos="v.", rules=["VERB.PRESENT.1PL"]), w("house", "khiknawch"), w("in", "ko")],
     ["present", "1pl", "postposition"], ""),
    ("We ate fish.", [w("We", "ni", rules=PRON), w("ate", "khipkhe", "eat", rules=["VERB.PAST.1PL"]), w("fish", "golch")],
     ["past", "1pl", "polysemy"], "golch = meat; fish."),
    ("You all write letters.", [w("You all", "tsi", "you all", rules=PRON), w("write", "isolle", rules=["VERB.PRESENT.2PL"]), w("letters", "khak", "letter (written document)", rules=["NOUN.PLURAL"])],
     ["present", "2pl", "plural", "vowel-allomorph"], "khak chosen over innel (message; letter) as the more specific entry."),
    ("You all ran to the tree.", [w("You all", "tsi", "you all", rules=PRON), w("ran", "mbikhsa", "run", rules=["VERB.PAST.2PL"]), w("tree", "ughotte"), w("to", "mbil")],
     ["past", "2pl", "postposition"], ""),
    ("They sing a song.", [w("They", "ho", rules=PRON), w("sing", "uchteots", rules=["VERB.PRESENT.3PL"]), w("song", "uchte")],
     ["present", "3pl", "vowel-allomorph"], ""),
    ("They went to the market.", [w("They", "ho", rules=PRON), w("went", "wo", "go", rules=["VERB.PAST.3PL"]), w("market", "khablodi"), w("to", "mbil")],
     ["past", "3pl", "hub-word-avoided", "postposition"], "go: wo used, not hub word mbu (come; go; arrive; ...)."),
    ("I will drink water.", [w("I", "kid", rules=PRON), particle("will", "mba", "VERB.FUTURE"), w("drink", "gakhku", pos="v."), w("water", "yald")],
     ["future", "1sg", "collision"], "mba is also the verb 'should'."),
    ("He is singing a song.", [w("He", "wu", "he", rules=PRON), particle("is", "mbils", "VERB.PROGRESSIVE"), w("singing", "uchteots", "sing"), w("song", "uchte")],
     ["progressive", "3sg"], ""),
    ("Give the dog a bone!", [w("Give", "lus", "give", "v.", rules=["VERB.IMPERATIVE"]), w("dog", "nohisu"), w("bone", "kulbokhki")],
     ["imperative", "s-v-io-o"], ""),
    ("Will you eat the bread?", [w("you", "lus", "you", "pron.", rules=PRON), particle("Will", "mba", "VERB.FUTURE"), w("eat", "khipkhe", rules=["VERB.QUESTION"]), w("bread", "ngahki")],
     ["question", "future", "2sg"], "Grammar doesn't say how the question prefix combines with person/tense prefixes; future avoids stacking. Assumption: nda- goes on the bare verb after mba."),
    ("The cat is in the house.", [w("cat", "ngats"), w("is", "kho", "be (located)", rules=["VERB.PRESENT.3SG"]), w("house", "khiknawch"), w("in", "ko")],
     ["present", "3sg", "polysemy-be", "postposition"], "be (located) = kho, not u."),
    ("The dogs are big.", [w("dogs", "nohisu", "dog", rules=["NOUN.PLURAL"]), w("are", "u", "be (permanent state)", rules=["VERB.PRESENT.3PL"]), w("big", "mbani")],
     ["present", "3pl", "plural", "polysemy-be"], "be (state) = u."),
    ("My mother has a red book.", [w("mother", "al"), w("My", "kigch", rules=POSS), w("has", "kult", "have", rules=["VERB.PRESENT.3SG"]), w("book", "tsisk", pos="n."), w("red", "ndikhu")],
     ["present", "3sg", "possessive", "adj-after-noun", "hub-word"], "Possessive after noun per team convention. have = kult (hub word; no more specific entry)."),
    ("My dog is bigger.", [w("dog", "nohisu"), w("My", "kigch", rules=POSS), w("is", "u", "be (permanent state)", rules=["VERB.PRESENT.3SG"]), w("bigger", "mbani", "big", rules=["ADJ.COMPARATIVE"])],
     ["comparative", "possessive", "3sg"], "No 'than' construction in the grammar, so no comparison object."),
    ("Our house is the biggest.", [w("house", "khiknawch"), w("Our", "lo", "our", rules=POSS), w("is", "u", "be (permanent state)", rules=["VERB.PRESENT.3SG"]), w("biggest", "mbani", "big", rules=["ADJ.SUPERLATIVE"])],
     ["superlative", "possessive", "3sg"], "Possessive after noun per team convention."),
    ("They saw me.", [w("They", "ho", rules=PRON), w("saw", "gegch", "see", rules=["VERB.PAST.3PL"]), w("me", "ndik", "me", rules=PRON)],
     ["past", "3pl", "accusative", "collision"], "ndik = 'me' and also the adverb 'today; now'."),
    ("I know that she reads.", [w("I", "kid", rules=PRON), w("know", "kimb", "know (a fact)", rules=["VERB.PRESENT.1SG"]), w("that", "ke", "that", "conj."), w("she", "kankh", rules=PRON), w("reads", "nang", "read", rules=["VERB.PRESENT.3SG"])],
     ["present", "1sg", "3sg", "polysemy-that"], "that = conjunction ke (not demonstrative tsedn). Subordinate clause assumed to keep S-V order."),
    ("The reader is happy.", [w("reader", "nang", "read", rules=["DER.DOER"]), w("is", "u", "be (permanent state)", rules=["VERB.PRESENT.3SG"]), w("happy", "elt")],
     ["oov", "derivation", "3sg"], "'reader' is not in the dictionary; derived as read + DOER (-ulch after a consonant)."),
    ("The teacher's book is new.", [w("book", "tsisk", pos="n."), w("teacher's", "chelch", "teacher", rules=["NOUN.POSSESSIVE", "CONV.POSS.ORDER"]), w("is", "u", "be (permanent state)", rules=["VERB.PRESENT.3SG"]), w("new", "tsemb")],
     ["possessive", "possessor-noun", "3sg"], "Possessor noun takes we-. Its position isn't in the grammar; placed after the possessed noun by extending the team possessive convention. Confirm."),
]

out = {"version": 1, "lang": "yopowi",
       "produced_by": "Drafted by Claude (Opus 5.5) with a script that looks up every stem in "
                      "YopowiDictionary.csv and applies affix allomorphs from YopowiGrammar.html. "
                      "Every word still needs a human check (SCRUM-93).",
       "sentences": []}
for i, (en, words, cats, notes) in enumerate(SENTENCES, 1):
    yo = " ".join(x["yo"] for x in words)
    end = en[-1]
    rules = []
    for x in words:
        rules += [r for r in x["rule"] if r not in rules]
    out["sentences"].append({
        "id": f"gs-{i:03d}", "english": en, "yopowi": yo[0].upper() + yo[1:] + end,
        "words": words, "rules": rules, "categories": cats,
        "drafted_by": "Claude (Opus 5.5)", "checked_by": "", "status": "draft", "notes": notes})

with open(OUT_PATH, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
for s in out["sentences"]:
    print(f"{s['id']}  {s['yopowi']:<45} {s['english']}")