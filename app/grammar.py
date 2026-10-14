"""Grammar at request time.

Grammar rules live in Postgres (grammar_rule, JSONB) and are read with app.services.grammar_service on every
request; nothing is kept between requests, so a re-ingest is visible without a restart (team decision, spec 7.10).

  - SqlGrammarSource: what the app uses. rules_for() = get_grammar_rules() per concept-tag group (GIN @>);
    grammar() = get_all_rules(), indexed for the target-language parser.
  - Grammar: an index over one request's rules (forms by IPA and spelling, collisions, rendering). A value, not a cache.
"""

import collections
from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property

from app.grammar_text import render_rule
from app.ingestion.parse_grammar import apply_orthography
from app.models.schemas import GrammarRule
from app.services import grammar_service


@dataclass(frozen=True)
class AffixForm:
    rule_key: str
    kind: str
    position: str
    ipa: str
    spelling: str
    condition: str | None
    is_else: bool


class Grammar:
    def __init__(self, rules: list[GrammarRule]):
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
        """Rules whose concept tags contain all tags of one requested group: the same test as SQL `concept_tags @> group`."""
        keys = {key for key, rule in self.rules.items() for g in tag_groups if g and set(g) <= set(rule.concept_tags)}
        return [self.rules[k] for k in sorted(keys)]

    def render(self, rules: list[GrammarRule]) -> str:
        return "\n".join(self.render_one(r) for r in rules)

    def render_one(self, rule: GrammarRule) -> str:
        return render_rule(rule.rule_key, rule.kind, rule.doc, self.ortho)

    def render_prompt(self, tag_groups: list[list[str]]) -> str:
        return self.render(self.rules_for(tag_groups))


class SqlGrammarSource:
    """Reads grammar from Postgres on every call (one short connection per call)."""

    def __init__(self, connect: Callable, lang: str):
        self.connect, self.lang = connect, lang

    def rules_for(self, tag_groups: list[list[str]]) -> list[GrammarRule]:
        conn = self.connect()
        try:
            found = {r.rule_key: r for g in tag_groups if g for r in grammar_service.get_grammar_rules(g, self.lang, conn)}
        finally:
            conn.close()
        return [found[k] for k in sorted(found)]

    def grammar(self) -> Grammar:
        conn = self.connect()
        try:
            return Grammar(grammar_service.get_all_rules(self.lang, conn))
        finally:
            conn.close()
