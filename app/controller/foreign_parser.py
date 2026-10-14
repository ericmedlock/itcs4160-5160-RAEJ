"""Target language -> English parser (rule-based; uses the lexicon registry and the request's Grammar).

1. Tokenize with longest match over multi-word dictionary entries.
2. Each token: exact spelling lookup, particle forms, then affix analysis (strip up to two spelled
   prefixes/suffixes, the stem must be a real word, the allomorph condition is checked on the stem's IPA).
3. Return ALL analyses. Collisions (an affix form that is also a word) are flagged, never resolved here:
   the LLM picks a reading with the grammar context.
"""

import re
from dataclasses import dataclass, field

from app.grammar import AffixForm, Grammar
from app.registry import LanguageRegistry, LexiconRegistry, Lexeme, strip_stress

VOWELS = set("aeiouyæøœɑɒɐəɛɜɞɪʊʌɔɯɨʉɘɵɤ")
# Letters joined by hyphens are one word: the LLM sometimes writes "cha-khipkhe" for prefix + stem.
_WORD = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*")


@dataclass
class Analysis:
    kind: str  # word | affixed | particle
    spelling: str
    lexeme_id: int | None = None
    pos_code: str | None = None
    gloss: str | None = None
    glosses: list[str] = field(default_factory=list)
    affixes: list[str] = field(default_factory=list)
    stem: str | None = None


@dataclass
class TokenAnalysis:
    token: str
    analyses: list[Analysis] = field(default_factory=list)
    ambiguous: bool = False
    collision_rules: list[str] = field(default_factory=list)


@dataclass
class ForeignParse:
    text: str
    tokens: list[TokenAnalysis]

    @property
    def unknown(self) -> list[str]:
        return [t.token for t in self.tokens if not t.analyses]

    @property
    def validity(self) -> float:
        return (sum(1 for t in self.tokens if t.analyses) / len(self.tokens)) if self.tokens else 0.0

    @property
    def rule_keys(self) -> list[str]:
        keys = {k for t in self.tokens for a in t.analyses for k in a.affixes}
        keys |= {k for t in self.tokens for k in t.collision_rules}
        return sorted(keys)


def tokenize(text: str, registry: LanguageRegistry) -> list[str]:
    words = [w.replace("-", "") for w in _WORD.findall(text.lower())]
    lexicon = registry.lexicon
    tokens, i = [], 0
    while i < len(words):
        for size in range(min(lexicon.max_words, len(words) - i), 1, -1):
            phrase = " ".join(words[i:i + size])
            if phrase in lexicon.multiword:
                tokens.append(phrase)
                i += size
                break
        else:
            tokens.append(words[i])
            i += 1
    return tokens


def _starts_with_vowel(ipa: str) -> bool:
    return strip_stress(ipa)[:1] in VOWELS


def _ends_with_vowel(ipa: str) -> bool:
    return strip_stress(ipa)[-1:] in VOWELS


def _holds(condition: str, stem_ipa: str) -> bool:
    return _starts_with_vowel(stem_ipa) if condition == "#V" else _ends_with_vowel(stem_ipa) if condition == "V#" else True


def _condition_ok(form: AffixForm, stem: Lexeme, registry: LanguageRegistry) -> bool:
    if form.condition:
        return _holds(form.condition, stem.ipa)
    if form.is_else:
        rule = registry.grammar.rules[form.rule_key]
        other = next((a["if"] for a in rule.doc.get("allomorphs", []) if "if" in a), None)
        return not _holds(other, stem.ipa) if other else True
    return True


def _word_analysis(lexeme: Lexeme, affixes: list[str], stem: str | None = None) -> Analysis:
    glosses = [s.gloss for s in lexeme.senses]
    return Analysis("affixed" if affixes else "word", lexeme.spelling, lexeme.lexeme_id, lexeme.pos_code,
                    glosses[0], glosses, list(affixes), stem)


def _strip(token: str, form: AffixForm) -> str | None:
    if not form.spelling or len(token) <= len(form.spelling):
        return None
    if form.position == "prefix" and token.startswith(form.spelling):
        return token[len(form.spelling):]
    if form.position == "suffix" and token.endswith(form.spelling):
        return token[:-len(form.spelling)]
    return None


AFFIX_POS = {"verb": "v", "noun": "n", "adj": "adj"}
SPELLED_VOWELS = set("aeiou")


def _rule(form: AffixForm, registry: LanguageRegistry):
    return registry.grammar.rules[form.rule_key]


def _pos_ok(rule_key: str, lexeme: Lexeme, registry: LanguageRegistry) -> bool:
    pos = registry.grammar.rules[rule_key].doc.get("pos")
    return pos not in AFFIX_POS or lexeme.pos_code == AFFIX_POS[pos]


def _is_agreement(rule_key: str, registry: LanguageRegistry) -> bool:
    return "agreement" in registry.grammar.rules[rule_key].concept_tags


def _holds_on_spelling(form: AffixForm, stem: str, registry: LanguageRegistry) -> bool:
    """Outer affix on an already-affixed stem: no lexeme IPA exists, so approximate the condition on spelling."""
    condition = form.condition
    negate = False
    if not condition and form.is_else:
        condition = next((a["if"] for a in _rule(form, registry).doc.get("allomorphs", []) if "if" in a), None)
        negate = True
    if not condition:
        return True
    value = stem[:1] in SPELLED_VOWELS if condition == "#V" else stem[-1:] in SPELLED_VOWELS
    return not value if negate else value


def _affix_analyses(token: str, registry: LanguageRegistry, depth: int, outer: list[str]) -> list[Analysis]:
    found = []
    for form in (f for f in registry.grammar.affix_forms if f.kind == "affix"):
        stem = _strip(token, form)
        if stem is None:
            continue
        if _is_agreement(form.rule_key, registry) and any(_is_agreement(k, registry) for k in outer):
            continue  # one agreement affix per word
        affixes = outer + [form.rule_key]
        for lexeme in registry.lexicon.by_spelling.get(stem, []):
            if not (_condition_ok(form, lexeme, registry) and _pos_ok(form.rule_key, lexeme, registry)):
                continue
            # Outer affixes must also fit the stem's word class unless a derivation (which can change it) is inside.
            if not form.rule_key.startswith("DER.") and not all(_pos_ok(k, lexeme, registry) for k in outer):
                continue
            found.append(_word_analysis(lexeme, affixes, stem))
        if depth > 1 and _holds_on_spelling(form, stem, registry):
            found.extend(_affix_analyses(stem, registry, depth - 1, affixes))
    return found


@dataclass(frozen=True)
class _Context:
    """What the helpers below call `registry`: the lexicon plus this request's grammar."""

    lexicon: LexiconRegistry
    grammar: Grammar


def analyze_token(token: str, registry: LanguageRegistry, grammar: Grammar, max_affixes: int = 2) -> TokenAnalysis:
    registry = _Context(registry.lexicon, grammar)
    token = token.lower()
    analyses = [_word_analysis(lx, []) for lx in registry.lexicon.by_spelling.get(token, [])]
    for form in registry.grammar.by_form.get(token, []):
        if form.kind == "particle":
            rule = registry.grammar.rules[form.rule_key]
            category = rule.doc.get("features", {}).get("category", "")
            analyses.append(Analysis("particle", token, gloss=f"{rule.doc.get('pos', '')} {category}".strip(), affixes=[form.rule_key]))
    if " " not in token:
        affixed = _affix_analyses(token, registry, max_affixes, [])
        if affixed:
            # Keep the simplest readings: fewer affixes first, deeper stacks only when nothing simpler exists.
            fewest = min(len(a.affixes) for a in affixed)
            analyses.extend(a for a in affixed if len(a.affixes) == fewest)

    unique, seen = [], set()
    for a in analyses:
        key = (a.kind, a.lexeme_id, tuple(a.affixes))
        if key not in seen:
            seen.add(key)
            unique.append(a)
    collision = registry.grammar.collisions.get(token)
    collision_rules = [collision.rule_key] if collision else []
    return TokenAnalysis(token, unique, ambiguous=bool(collision_rules) or len(unique) > 1, collision_rules=collision_rules)


def parse(text: str, registry: LanguageRegistry, grammar: Grammar) -> ForeignParse:
    return ForeignParse(text, [analyze_token(t, registry, grammar) for t in tokenize(text, registry)])


def _describe(a: Analysis, registry: LanguageRegistry) -> str:
    if a.kind == "particle":
        return f"particle {', '.join(a.affixes)} ({a.gloss})"
    glosses = a.glosses[:4]
    more = f"; +{len(a.glosses) - 4} more" if len(a.glosses) > 4 else ""
    text = f"{a.spelling} [{registry.lexicon.pos_label(a.pos_code)}] '{'; '.join(glosses)}{more}'"
    return text + (f" + {' + '.join(a.affixes)}" if a.affixes else "")


def format_analyses(parse_result: ForeignParse, registry: LanguageRegistry) -> str:
    lines = []
    for t in parse_result.tokens:
        if not t.analyses:
            lines.append(f"- {t.token}: (unknown word)")
            continue
        flag = " AMBIGUOUS" if t.ambiguous else ""
        lines.append(f"- {t.token}{flag}: " + " | ".join(_describe(a, registry) for a in t.analyses))
    return "\n".join(lines)
