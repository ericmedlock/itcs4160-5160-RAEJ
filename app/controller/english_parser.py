"""English parser (rule-based, spaCy): lemmas to look up + grammar concept tags.

Concept tags come in groups; a grammar rule is selected when all of its tags are inside one group
(see app.grammar.Grammar.rules_for and grammar_service.get_grammar_rules), e.g. ["verb", "past", "1sg", "agreement"] -> VERB.PAST.1SG.
"""

from collections.abc import Container
from dataclasses import dataclass, field

from app.models.schemas import ParsedSegment
from app.nlp.lemmatizer import LemmaNormalizer

ARTICLES = {"a", "an", "the"}
SKIP_POS = {"PUNCT", "SPACE", "SYM", "X"}
SUBJECT_DEPS = {"nsubj", "nsubjpass", "csubj", "expl"}
NON_FINITE_DEPS = {"xcomp", "amod", "acl", "pcomp", "relcl_inf"}
ALWAYS = [["typology", "word_order"], ["orthography", "spelling"]]
_normalizer = LemmaNormalizer()


@dataclass
class LookupItem:
    text: str
    lemma: str
    pos: str
    token_indices: tuple[int, ...]


@dataclass
class EnglishParse:
    text: str
    segments: list[ParsedSegment]
    items: list[LookupItem]
    tag_groups: list[list[str]] = field(default_factory=list)


def _add(groups: list[list[str]], group: list[str]) -> None:
    if group not in groups:
        groups.append(group)


def _person_number(subject) -> str:
    if any(child.dep_ == "conj" for child in subject.children):
        return "3pl"
    if subject.pos_ == "PRON":
        person = (subject.morph.get("Person") or ["3"])[0]
        number = "pl" if subject.morph.get("Number") == ["Plur"] else "sg"
        return f"{person}{number}"
    return "3pl" if subject.morph.get("Number") == ["Plur"] else "3sg"


def _subject(verb):
    for child in verb.children:
        if child.dep_ in SUBJECT_DEPS:
            return child
    if verb.dep_ == "conj" and verb.head is not verb:
        return _subject(verb.head)
    return None


def _clause_groups(verb, is_question: bool) -> list[list[str]]:
    groups: list[list[str]] = []
    auxes = [c for c in verb.children if c.dep_ in ("aux", "auxpass")]
    aux_lemmas = {a.lemma_.lower() for a in auxes}
    if any(a.lemma_.lower() == "to" for a in auxes) or verb.dep_ in NON_FINITE_DEPS:
        return groups
    if aux_lemmas & {"will", "shall"}:
        _add(groups, ["verb", "future"])
    if verb.tag_ == "VBG" and any(a.lemma_.lower() == "be" and a.dep_ == "aux" for a in auxes):
        _add(groups, ["verb", "progressive"])
    if verb.tag_ == "VBN" and "have" in aux_lemmas:
        _add(groups, ["verb", "perfect"])
    if any(a.dep_ == "auxpass" for a in auxes) or any(c.dep_ == "nsubjpass" for c in verb.children):
        _add(groups, ["verb", "passive"])
    subject = _subject(verb)
    if verb.dep_ == "ROOT" and verb.tag_ == "VB" and not auxes and subject is None and not is_question:
        _add(groups, ["verb", "imperative"])
        return groups
    if subject is None:
        return groups
    past = verb.tag_ == "VBD" or any(a.tag_ == "VBD" for a in auxes)
    _add(groups, ["verb", "past" if past else "present", _person_number(subject), "agreement"])
    return groups


def _is_clause_verb(token) -> bool:
    if token.pos_ == "VERB":
        return True
    # Copula used as the main verb: "The house is big."
    return token.pos_ == "AUX" and token.dep_ in ("ROOT", "conj", "ccomp", "advcl") and token.lemma_.lower() == "be"


def _keep_for_lookup(token) -> bool:
    lemma = token.lemma_.lower()
    if token.pos_ in SKIP_POS or lemma in ARTICLES:
        return False
    if token.tag_ == "POS":  # possessive 's
        return False
    if token.pos_ == "AUX" and not _is_clause_verb(token):
        return False
    if token.pos_ == "PART" and lemma == "to":
        return False
    if lemma in ("more", "most") and token.head.tag_ in ("JJ", "RB"):  # comparative/superlative markers
        return False
    return True


def parse(source_text: str, known_glosses: Container[str] = frozenset()) -> EnglishParse:
    doc = _normalizer.nlp(source_text)
    segments = [ParsedSegment(text=t.text, lemma=t.lemma_, part_of_speech=t.pos_) for t in doc if not t.is_punct and not t.is_space]
    groups: list[list[str]] = []

    for sentence in doc.sents:
        is_question = sentence.text.strip().endswith("?")
        if is_question:
            _add(groups, ["verb", "question"])
        for token in sentence:
            if _is_clause_verb(token):
                for group in _clause_groups(token, is_question):
                    _add(groups, group)
            if token.tag_ in ("NNS", "NNPS"):
                _add(groups, ["noun", "plural"])
            if token.tag_ == "POS":
                _add(groups, ["noun", "possessive"])
            if token.tag_ == "PRP$":
                _add(groups, ["possessive", "determiner"])
            if token.tag_ == "PRP":
                _add(groups, ["pronoun"])
            if token.tag_ in ("JJR", "RBR") or (token.lemma_.lower() == "more" and token.head.tag_ == "JJ"):
                _add(groups, ["adj", "comparative"])
            if token.tag_ in ("JJS", "RBS") or (token.lemma_.lower() == "most" and token.head.tag_ == "JJ"):
                _add(groups, ["adj", "superlative"])
    for group in ALWAYS:
        _add(groups, group)

    kept = [t for t in doc if _keep_for_lookup(t)]
    items, i = [], 0
    while i < len(kept):
        matched = False
        for size in (3, 2):
            window = kept[i:i + size]
            if len(window) == size and all(b.i == a.i + 1 for a, b in zip(window, window[1:])):
                phrase = " ".join(t.lemma_.lower() for t in window)
                if phrase in known_glosses:
                    items.append(LookupItem(" ".join(t.text for t in window), phrase, window[0].pos_, tuple(t.i for t in window)))
                    i += size
                    matched = True
                    break
        if not matched:
            token = kept[i]
            lemma = token.lemma_.lower()
            if lemma not in known_glosses and token.text.lower() in known_glosses:
                lemma = token.text.lower()  # spaCy slips like specimen -> "speciman": the word as written is a gloss
            items.append(LookupItem(token.text, lemma, token.pos_, (token.i,)))
            i += 1
    return EnglishParse(source_text, segments, items, groups)
