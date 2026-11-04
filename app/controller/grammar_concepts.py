"""
Per-sentence grammar rule selection for the RAG prompt (SCRUM-86).

identify_concepts() reads the English sentence with spaCy (tags, morphology
and the dependency parse) and returns one concept-tag list per grammar rule
the translation needs. select_rules() fetches those rules with SQL at
runtime (grammar_service; no registry, no cache), plus the rules every
sentence needs.

Mapping (general English grammar; one finite verb = one clause):
  - always: TYPOLOGY, ORTHOGRAPHY and every derivation rule (word
    formation can't be predicted from the English grammar);
  - tense from the finite verb or auxiliary (VBD past; VBP/VBZ, or VB with
    a subject, present; "could" past, other modals present) and person from
    its subject: pronoun Person/Number, noun Number (3sg/3pl), coordinated
    subject plural; "you" has no number, so it gets both 2sg and 2pl;
  - will/shall + verb: future particle, CONV.FUTURE.PERSON and the PRESENT
    person rule (the future verb keeps its present-tense person prefix);
  - be + VBG progressive, have + VBN perfect, passive auxiliary passive,
    a root VB with no subject imperative, a final "?" question
    (+ CONV.VERB.PREFIX_ORDER), be + adjective CONV.BE.PREDICATIVE_ADJ;
  - plural noun, possessive 's or noun "of" noun (+ CONV.POSS.ORDER),
    possessive determiner (+ CONV.POSS.ORDER), any pronoun,
    comparative/superlative adjective; articles: no rule.

LLM fallback: only for a verb whose past and present forms are the same
(SAME_PAST_PRESENT, e.g. "read"), used bare, with no auxiliary and a
subject other than 3sg ("she read" can only be past). The model returns
{"concepts": [[...], ...]}; a tag set with any tag not used by a grammar
rule is dropped.
If the call or its reply fails, the verb gets both its past and present
rules.
"""

import json
import re

from langchain_core.messages import HumanMessage, SystemMessage

from app.llm.base import LLMError
from app.llm.client import get_llm_client
from app.models.schemas import GrammarRule
from app.nlp.lemmatizer import LemmaNormalizer
from app.services import grammar_service

ALWAYS_KINDS = ("typology", "orthography")
DERIVATION = ["derivation"]
CONV_POSS = ["possessive", "word_order", "convention"]
CONV_FUTURE = ["verb", "future", "convention"]
CONV_BE_ADJ = ["verb", "be", "adj", "convention"]
CONV_QUESTION = ["verb", "question", "convention"]

FUTURE_AUX = {"will", "shall"}
PAST_MODALS = {"could"}
# English verbs whose past and present forms are spelled the same.
SAME_PAST_PRESENT = frozenset({
    "bet", "broadcast", "burst", "cast", "cost", "cut", "fit", "hit", "hurt", "let", "put",
    "quit", "read", "set", "shed", "shut", "slit", "split", "spread", "thrust", "upset",
})
NOMINAL = {"NOUN", "PROPN"}

SYSTEM_PROMPT = "You identify English grammar features. Reply with JSON only."


def _person_number(token) -> list[str]:
    """Person/number tags for one subject token (a pronoun or a noun)."""
    person = token.morph.get("Person")
    number = token.morph.get("Number")
    if token.pos_ == "PRON" and person:
        if not number:  # "you": singular or plural
            return [f"{person[0]}sg", f"{person[0]}pl"]
        return [f"{person[0]}{'pl' if number[0] == 'Plur' else 'sg'}"]
    return ["3pl" if number == ["Plur"] else "3sg"]


def _subject_persons(verb) -> list[str]:
    """Person/number tags of the verb's subject; [] if it has none."""
    subject = next((c for c in verb.children if c.dep_ in ("nsubj", "nsubjpass", "expl")), None)
    if subject is None and verb.dep_ == "relcl":
        subject = verb.head  # "the man who walks": agrees with the noun
    if subject is None:
        return []
    if subject.dep_ == "expl":  # "there are dogs": agrees with the noun after the verb
        subject = next((c for c in verb.children if c.dep_ == "attr"), subject)
    if subject.tag_ in ("WP", "WDT") and verb.dep_ == "relcl":
        subject = verb.head
    conjuncts = [c for c in subject.conjuncts]
    if conjuncts:  # "Tom and I": plural, the lowest person wins
        persons = {_person_number(t)[0][0] for t in [subject, *conjuncts]}
        return [f"{min(persons)}pl"]
    return _person_number(subject)


def _clause_concepts(verb, concepts: list, ambiguous: list) -> None:
    """Tense, person, aspect and voice concepts for one clause head."""
    auxes = [c for c in verb.children if c.dep_ in ("aux", "auxpass") and c.tag_ != "TO"]
    persons = _subject_persons(verb)
    if not auxes and verb.tag_ == "VB" and not persons:
        if verb.dep_ == "ROOT":
            _add(concepts, ["verb", "imperative"])
        return  # infinitive or bare verb after a modal: no rule
    if not auxes and verb.tag_ not in ("VBD", "VBP", "VBZ", "VB", "VBN"):
        return  # participle or gerund without its own clause

    lemmas = {a.lemma_.lower() for a in auxes}
    if "be" in lemmas and verb.tag_ == "VBG":
        _add(concepts, ["verb", "progressive"])
    if "have" in lemmas and verb.tag_ == "VBN":
        _add(concepts, ["verb", "perfect"])
    if any(a.dep_ == "auxpass" for a in auxes):
        _add(concepts, ["verb", "passive"])

    modals = [a for a in auxes if a.tag_ == "MD"]
    finite = auxes[0] if auxes else verb
    if modals and modals[0].lemma_.lower() in FUTURE_AUX:
        _add(concepts, ["verb", "future"])
        _add(concepts, CONV_FUTURE)
        tense = "present"
    elif modals:
        tense = "past" if modals[0].lower_ in PAST_MODALS else "present"
    elif finite.tag_ in ("VBD", "VBN"):
        tense = "past"
    else:
        tense = "present"

    if (not auxes and verb.lower_ in SAME_PAST_PRESENT and verb.lower_ == verb.lemma_.lower()
            and persons and persons != ["3sg"]):
        ambiguous.append((verb.text, persons))
        return
    for person in persons:
        _add(concepts, ["verb", tense, person])


def _add(concepts: list, tags: list[str]) -> None:
    if tags not in concepts:
        concepts.append(tags)


def _ask_llm(text: str, ambiguous: list, lang: str, llm) -> list[list[str]]:
    """Concepts for the ambiguous verbs from the LLM; both tenses if it fails."""
    both = [["verb", tense, person] for _, persons in ambiguous
            for tense in ("past", "present") for person in persons]
    known = {tag for rule in grammar_service.get_all_rules(lang) for tag in rule.concept_tags}
    verbs = ", ".join(f'"{verb}"' for verb, _ in ambiguous)
    question = (
        f'Sentence: "{text}"\n'
        f"The verb {verbs} has the same form in the past and present tense. "
        "List the grammar concepts the sentence needs as JSON: "
        '{"concepts": [["verb", "past" or "present", "<person>"], ...]}. '
        f"Use only these tags: {', '.join(sorted(known))}."
    )
    try:
        reply = (llm or get_llm_client()).generate([SystemMessage(SYSTEM_PROMPT), HumanMessage(question)])
        found = re.search(r"\{.*\}", reply.text, re.DOTALL)
        sets = json.loads(found.group(0))["concepts"] if found else []
    except (LLMError, ValueError, KeyError, TypeError):
        return both
    # A set with an unknown tag is dropped whole: stripping the tag could
    # leave e.g. ["verb"], which matches every verb rule.
    valid = [tags for tags in sets if isinstance(tags, list) and tags and all(t in known for t in tags)]
    return valid or both


def identify_concepts(text: str, lang: str = "yopowi", llm=None) -> list[list[str]]:
    """One concept-tag list per grammar rule the sentence needs (always-on rules excluded).

    Args:
        text: the English sentence.
        lang: lang.code; only used to check LLM fallback tags against the grammar.
        llm: chat client for the fallback; get_llm_client() if None. Only
            called for an ambiguous verb (see module docstring).
    """
    doc = LemmaNormalizer().nlp(text)
    concepts: list[list[str]] = []
    ambiguous: list = []
    for token in doc:
        if token.tag_ in ("NNS", "NNPS"):
            _add(concepts, ["noun", "plural"])
        if token.tag_ == "POS" or (
            token.lower_ == "of" and token.head.pos_ in NOMINAL
            and any(c.dep_ == "pobj" and c.pos_ in NOMINAL for c in token.children)
        ):
            _add(concepts, ["noun", "possessive"])
            _add(concepts, CONV_POSS)
        if token.tag_ == "PRP$":
            _add(concepts, ["possessive", "determiner"])
            _add(concepts, CONV_POSS)
        if token.tag_ == "PRP":
            _add(concepts, ["pronoun"])
        if token.tag_ in ("JJR", "RBR") and (token.pos_ == "ADJ" or token.head.pos_ == "ADJ"):
            _add(concepts, ["adj", "comparative"])
        if token.tag_ in ("JJS", "RBS") and (token.pos_ == "ADJ" or token.head.pos_ == "ADJ"):
            _add(concepts, ["adj", "superlative"])
        if token.pos_ == "ADJ" and token.dep_ in ("acomp", "attr") and token.head.lemma_ == "be":
            _add(concepts, CONV_BE_ADJ)
        if token.pos_ in ("VERB", "AUX") and token.dep_ not in ("aux", "auxpass"):
            _clause_concepts(token, concepts, ambiguous)
    if text.rstrip().endswith("?"):
        _add(concepts, ["verb", "question"])
        _add(concepts, CONV_QUESTION)
    if ambiguous:
        for tags in _ask_llm(text, ambiguous, lang, llm):
            _add(concepts, tags)
    return concepts


def select_rules(text: str, lang: str, llm=None) -> list[GrammarRule]:
    """The grammar rules for one sentence's RAG prompt, fetched with SQL.

    Always TYPOLOGY, ORTHOGRAPHY and the derivation rules, plus every rule
    whose concept_tags contain one of identify_concepts(text). Each rule once.
    """
    rules: dict[str, GrammarRule] = {}
    for kind in ALWAYS_KINDS:
        rules.update((r.rule_key, r) for r in grammar_service.get_rules_by_kind(kind, lang))
    for tags in [DERIVATION, *identify_concepts(text, lang, llm)]:
        rules.update((r.rule_key, r) for r in grammar_service.get_grammar_rules(tags, lang))
    return list(rules.values())
