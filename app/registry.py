"""In-memory LanguageRegistry: the lexicon, loaded once at startup.

Postgres stays the source of truth. Grammar is NOT held here: it is read from Postgres on every request
(app.grammar, app.services.grammar_service). The startup check still counts grammar rules (SQL COUNT), so the
app refuses to start on an empty or half-ingested database.
"""

import collections
import re
from dataclasses import dataclass

from app.models.schemas import GrammarRuleRecord, LexemeRecord

STRESS = re.compile("[ˈˌ]")
HUB_THRESHOLD = 10
DEFAULT_POS_LABELS = {
    "n": "noun", "v": "verb", "adj": "adjective", "adv": "adverb", "prep": "preposition/postposition",
    "pron": "pronoun", "det": "determiner", "num": "numeral", "conj": "conjunction", "interj": "interjection",
    "dem": "demonstrative", "part": "particle",
}


class RegistryError(RuntimeError):
    pass


def resolve_lang_code(conn, code: str | None) -> str:
    """The configured language (RAEJ_LANG_CODE / --lang-code), or the only language in the database. No hard-coded default."""
    if code:
        return code
    with conn.cursor() as cur:
        cur.execute("SELECT code FROM lang ORDER BY code")
        codes = [row[0] for row in cur.fetchall()]
    if len(codes) == 1:
        return codes[0]
    if not codes:
        raise RegistryError("no language in the database; run the ingest pipeline first")
    raise RegistryError(f"several languages are loaded ({', '.join(codes)}); set RAEJ_LANG_CODE (or --lang-code) to one of them")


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


class LanguageRegistry:
    def __init__(self, code: str, name: str, lang_id: int, lexicon: LexiconRegistry, grammar_rule_count: int):
        self.code, self.name, self.lang_id = code, name, lang_id
        self.lexicon = lexicon
        self.counts = {
            "lexeme": len(lexicon.lexemes),
            "sense": sum(lx.sense_count for lx in lexicon.lexemes.values()),
            "grammar_rule": grammar_rule_count,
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
        return cls(code, name, lang_id, LexiconRegistry(built, pos_labels or DEFAULT_POS_LABELS), len(rules))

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
            cur.execute("SELECT count(*) FROM grammar_rule WHERE lang_id = %s", (lang_id,))
            grammar_rule_count = cur.fetchone()[0]
        registry = cls(code, name, lang_id, LexiconRegistry(lexemes, pos_labels), grammar_rule_count)
        expected = (source_meta or {}).get("counts")
        if expected:
            registry.check_counts(expected)
        return registry
