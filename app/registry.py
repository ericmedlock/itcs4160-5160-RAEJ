"""In-memory LanguageRegistry: the lexicon and grammar, loaded once at startup.

Postgres stays the source of truth; requests read from here (only out-of-vocabulary
semantic search goes to the database per request).
"""

import collections
import re
from dataclasses import dataclass
from functools import cached_property

from app.grammar_text import render_rule
from app.ingestion.parse_grammar import apply_orthography
from app.models.schemas import GrammarRule, GrammarRuleRecord, LexemeRecord

STRESS = re.compile("[ˈˌ]")
HUB_THRESHOLD = 10
DEFAULT_POS_LABELS = {
    "n": "noun", "v": "verb", "adj": "adjective", "adv": "adverb", "prep": "preposition/postposition",
    "pron": "pronoun", "det": "determiner", "num": "numeral", "conj": "conjunction", "interj": "interjection",
    "dem": "demonstrative", "part": "particle",
}


class RegistryError(RuntimeError):
    pass


def strip_stress(ipa: str) -> str:
    return STRESS.sub("", ipa)


@dataclass(frozen=True)
class Sense:
    sense_id: int
    sense_order: int
    gloss: str
    gloss_norm: str
    qualifier: str | None


@dataclass(frozen=True)
class Lexeme:
    lexeme_id: int
    spelling: str
    ipa: str
    pos_code: str
    senses: tuple[Sense, ...]
    is_derived: bool = False

    @property
    def sense_count(self) -> int:
        return len(self.senses)

    @property
    def is_hub(self) -> bool:
        return self.sense_count >= HUB_THRESHOLD


class LexiconRegistry:
    def __init__(self, lexemes: list[Lexeme], pos_labels: dict[str, str]):
        self.lexemes = {lx.lexeme_id: lx for lx in lexemes}
        self.pos_labels = pos_labels
        by_gloss: dict[str, dict[int, tuple[Lexeme, Sense]]] = collections.defaultdict(dict)
        self.by_spelling: dict[str, list[Lexeme]] = collections.defaultdict(list)
        self.by_ipa: dict[str, list[Lexeme]] = collections.defaultdict(list)
        self.multiword: set[str] = set()
        for lx in sorted(lexemes, key=lambda x: x.lexeme_id):
            for sense in lx.senses:
                by_gloss[sense.gloss_norm].setdefault(lx.lexeme_id, (lx, sense))  # first sense per lexeme
            self.by_spelling[lx.spelling.lower()].append(lx)
            self.by_ipa[strip_stress(lx.ipa)].append(lx)
            if " " in lx.spelling:
                self.multiword.add(lx.spelling.lower())
        # Most specific word first: fewer senses wins, then lower lexeme_id.
        self.by_gloss = {g: sorted(c.values(), key=lambda pair: (pair[0].sense_count, pair[0].lexeme_id)) for g, c in by_gloss.items()}
        self.max_words = max((len(s.split()) for s in self.multiword), default=1)
        self.stems = set(self.by_ipa)

    def pos_label(self, pos_code: str) -> str:
        return self.pos_labels.get(pos_code, pos_code)


@dataclass(frozen=True)
class AffixForm:
    rule_key: str
    kind: str
    position: str
    ipa: str
    spelling: str
    condition: str | None
    is_else: bool


class GrammarRegistry:
    def __init__(self, rules: list[GrammarRule], lang_name: str):
        self.lang_name = lang_name
        self.rules = {r.rule_key: r for r in rules}
        ortho = self.rules.get("ORTHOGRAPHY")
        self.ortho: list[list[str]] = ortho.doc.get("ipa_to_spelling", []) if ortho else []
        self.by_tag: dict[str, set[str]] = collections.defaultdict(set)
        self.by_form: dict[str, list[AffixForm]] = collections.defaultdict(list)
        self.collisions: dict[str, GrammarRule] = {}
        for rule in rules:
            for tag in rule.concept_tags:
                self.by_tag[tag].add(rule.rule_key)
            if rule.kind in ("affix", "particle"):
                for a in rule.doc.get("allomorphs", []):
                    form = AffixForm(rule.rule_key, rule.kind, a["position"], a["ipa"], self.spell(a["ipa"]), a.get("if"), bool(a.get("else")))
                    self.by_form[form.ipa].append(form)
                    if form.spelling != form.ipa:
                        self.by_form[form.spelling].append(form)
            if rule.kind == "collision":
                self.collisions[rule.doc["ipa"]] = rule
                self.collisions[self.spell(rule.doc["ipa"])] = rule

    def spell(self, ipa: str) -> str:
        return apply_orthography(ipa, self.ortho)

    @cached_property
    def affix_forms(self) -> list[AffixForm]:
        seen, forms = set(), []
        for group in self.by_form.values():
            for form in group:
                if id(form) not in seen:
                    seen.add(id(form))
                    forms.append(form)
        return forms

    def rules_for(self, tag_groups: list[list[str]]) -> list[GrammarRule]:
        """Rules whose concept tags are all inside one requested group (so 'past'+'1sg' never pulls in 'past'+'2sg')."""
        wanted = [set(g) for g in tag_groups]
        keys = {key for key, rule in self.rules.items() if rule.concept_tags and any(set(rule.concept_tags) <= g for g in wanted)}
        return [self.rules[k] for k in sorted(keys)]

    def render(self, rules: list[GrammarRule]) -> str:
        return "\n".join(render_rule(r.rule_key, r.kind, r.doc, self.ortho) for r in rules)

    def render_prompt(self, tag_groups: list[list[str]]) -> str:
        return self.render(self.rules_for(tag_groups))


class LanguageRegistry:
    def __init__(self, code: str, name: str, lang_id: int, lexicon: LexiconRegistry, grammar: GrammarRegistry):
        self.code, self.name, self.lang_id = code, name, lang_id
        self.lexicon, self.grammar = lexicon, grammar
        self.counts = {
            "lexeme": len(lexicon.lexemes),
            "sense": sum(lx.sense_count for lx in lexicon.lexemes.values()),
            "grammar_rule": len(grammar.rules),
        }
        if not self.counts["lexeme"] or not self.counts["grammar_rule"]:
            raise RegistryError(f"registry for {code!r} is empty ({self.counts}); run the ingest pipeline first")

    def check_counts(self, expected: dict) -> None:
        mismatches = {k: (v, expected[k]) for k, v in self.counts.items() if k in expected and expected[k] != v}
        if mismatches:
            detail = ", ".join(f"{k}: loaded {got}, last ingest {want}" for k, (got, want) in mismatches.items())
            raise RegistryError(f"registry for {self.code!r} does not match the last ingest report ({detail})")

    @classmethod
    def from_records(cls, code: str, name: str, lexemes: list[LexemeRecord], rules: list[GrammarRuleRecord],
                     pos_labels: dict[str, str] | None = None, lang_id: int = 1) -> "LanguageRegistry":
        built, sense_id = [], 0
        for lexeme_id, record in enumerate(lexemes, start=1):
            senses = []
            for s in record.senses:
                sense_id += 1
                senses.append(Sense(sense_id, s.sense_order, s.gloss, s.gloss_norm, s.qualifier))
            built.append(Lexeme(lexeme_id, record.spelling, record.ipa, record.pos_code, tuple(senses)))
        grammar_rules = [GrammarRule(rule_key=r.rule_key, lang=code, kind=r.kind, concept_tags=r.concept_tags, doc=r.doc) for r in rules]
        return cls(code, name, lang_id, LexiconRegistry(built, pos_labels or DEFAULT_POS_LABELS), GrammarRegistry(grammar_rules, name))

    @classmethod
    def load(cls, conn, code: str) -> "LanguageRegistry":
        with conn.cursor() as cur:
            cur.execute("SELECT lang_id, name, source_meta FROM lang WHERE code = %s", (code,))
            row = cur.fetchone()
            if row is None:
                raise RegistryError(f"language {code!r} is not in the database; run the ingest pipeline first")
            lang_id, name, source_meta = row
            cur.execute("SELECT pos_code, label FROM pos")
            pos_labels = dict(cur.fetchall())
            cur.execute(
                """SELECT x.lexeme_id, x.spelling, x.ipa, x.pos_code, x.is_derived,
                          s.sense_id, s.sense_order, s.gloss, s.gloss_norm, s.qualifier
                   FROM lexeme x JOIN sense s USING (lexeme_id)
                   WHERE x.lang_id = %s ORDER BY x.lexeme_id, s.sense_order""",
                (lang_id,),
            )
            grouped: dict[int, dict] = {}
            for lexeme_id, spelling, ipa, pos_code, is_derived, sense_id, order, gloss, gloss_norm, qualifier in cur.fetchall():
                entry = grouped.setdefault(lexeme_id, {"row": (spelling, ipa, pos_code, is_derived), "senses": []})
                entry["senses"].append(Sense(sense_id, order, gloss, gloss_norm, qualifier))
            lexemes = [Lexeme(lid, *e["row"][:3], tuple(e["senses"]), e["row"][3]) for lid, e in grouped.items()]
            cur.execute("SELECT rule_key, kind, concept_tags, doc FROM grammar_rule WHERE lang_id = %s ORDER BY rule_key", (lang_id,))
            rules = [GrammarRule(rule_key=k, lang=code, kind=kind, concept_tags=tags, doc=doc) for k, kind, tags, doc in cur.fetchall()]
        registry = cls(code, name, lang_id, LexiconRegistry(lexemes, pos_labels), GrammarRegistry(rules, name))
        expected = (source_meta or {}).get("counts")
        if expected:
            registry.check_counts(expected)
        return registry
