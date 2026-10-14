"""Render grammar_rule documents as compact text for the LLM prompt.

Forms are shown as "spelling /IPA/": the LLM writes spelling, the IPA is the source of truth.
Used by the Spark Gold job (grammar_snippet) and by app.grammar.Grammar at request time.
"""

from app.ingestion.parse_grammar import apply_orthography

CONDITION_TEXT = {"#V": "if the stem starts with a vowel", "V#": "if the stem ends with a vowel"}
PERSON_TEXT = {"1SG": "I", "2SG": "you (one)", "3SG": "he/she/it", "3SG.M": "he", "3SG.F": "she",
               "1PL": "we", "2PL": "you (all)", "3PL": "they"}


def _form(ipa: str, position: str, ortho: list[list[str]]) -> str:
    spelled = apply_orthography(ipa, ortho)
    if position == "prefix":
        return f"{spelled}- /{ipa}-/"
    if position == "suffix":
        return f"-{spelled} /-{ipa}/"
    return f"{spelled} /{ipa}/"


def _allomorphs(allomorphs: list[dict], ortho: list[list[str]]) -> str:
    parts = []
    for a in allomorphs:
        form = _form(a["ipa"], a["position"], ortho)
        if "if" in a:
            parts.append(f"{form} {CONDITION_TEXT.get(a['if'], a['if'])}")
        elif a.get("else"):
            parts.append(f"otherwise {form}")
        else:
            parts.append(form)
    return "; ".join(parts)


def _features(doc: dict) -> str:
    features = doc.get("features", {})
    if "tense" in features:
        person = features["person_number"]
        return f"{doc.get('pos', '')} {features['tense']} tense, {person} ({PERSON_TEXT.get(person, person)})"
    if "category" in features:
        return f"{doc.get('pos', '')} {features['category']}"
    if "derivation" in features:
        return f"derivation {features['derivation']}"
    return ""


def render_rule(rule_key: str, kind: str, doc: dict, ortho: list[list[str]]) -> str:
    if kind == "affix":
        positions = {a["position"] for a in doc.get("allomorphs", [])}
        what = "prefix" if positions == {"prefix"} else "suffix" if positions == {"suffix"} else "affix"
        return f"{rule_key} [{_features(doc)}]: {what} {_allomorphs(doc.get('allomorphs', []), ortho)}"
    if kind == "particle":
        forms = ", ".join(_form(a["ipa"], "word", ortho) for a in doc.get("allomorphs", []))
        return f"{rule_key} [{_features(doc)}]: separate word {forms} before the {doc.get('pos', 'word')}"
    if kind == "pronoun_set":
        rows = []
        for person, forms in doc.items():
            cells = ", ".join(
                f"{'subject' if case == 'nom' else 'object' if case == 'acc' else case} {apply_orthography(ipa, ortho)}"
                for case, ipa in forms.items()
            )
            rows.append(f"{person}: {cells}")
        return f"{rule_key} pronouns ({'; '.join(rows)})"
    if kind == "possessive_set":
        rows = [f"{person}: {apply_orthography(ipa, ortho)}" for person, ipa in doc.items()]
        return f"{rule_key} possessive determiners ({'; '.join(rows)})"
    if kind == "orthography":
        rules = ", ".join(f"{a}→{b}" for a, b in doc.get("ipa_to_spelling", []))
        return f"{rule_key}: spell IPA with these ordered replacements: {rules}. #V = stem starts with a vowel, V# = stem ends with a vowel."
    if kind == "typology":
        adjective = {"after_noun": "after the noun", "before_noun": "before the noun"}.get(doc.get("adjective"), doc.get("adjective"))
        adposition = {"postposition": "postpositions (after the noun)", "preposition": "prepositions"}.get(doc.get("adposition"), doc.get("adposition"))
        articles = "no articles (no 'the' or 'a')" if doc.get("articles") == "none" else f"articles: {doc.get('articles')}"
        return (f"{rule_key}: word order {doc.get('word_order')}; adjectives go {adjective}; {adposition}; "
                f"{articles}; number base {doc.get('number_base')}.")
    if kind == "collision":
        return (f"{rule_key}: the form {_form(doc['ipa'], 'word', ortho)} is both {', '.join(doc.get('affix_rules', []))} "
                f"and the word {', '.join(doc.get('lexemes', []))}; it can be read either way.")
    return f"{rule_key}: {doc}"
