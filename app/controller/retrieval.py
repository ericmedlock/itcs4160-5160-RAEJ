"""English lemma -> candidate target-language words.

1. Exact match on sense.gloss_norm, most specific word first.
2. On a miss (open-class words only): pgvector semantic search above a similarity threshold.
3. Still a miss: out-of-vocabulary (OOV). The request continues; the LLM and UI see the OOV list.
Hub words (>= 10 senses) show only the matched sense plus "(also: ..., +N more)".
"""

from dataclasses import dataclass, field

from app.controller.english_parser import LookupItem
from app.controller.fallback import OOVWord, handle_no_match
from app.registry import LanguageRegistry, Lexeme, Sense
from app.services.vector_service import query_text

MAX_CANDIDATES = 3
HUB_ALSO = 3
VECTOR_POS = {"NOUN", "VERB", "ADJ", "ADV"}


@dataclass
class CandidateView:
    lexeme_id: int
    spelling: str
    pos_code: str
    pos_label: str
    gloss: str
    qualifier: str | None
    sense_count: int
    also: list[str] = field(default_factory=list)
    more: int = 0
    similarity: float | None = None


@dataclass
class RetrievedEntry:
    english: str
    lemma: str
    match: str
    candidates: list[CandidateView]


@dataclass
class Retrieval:
    entries: list[RetrievedEntry] = field(default_factory=list)
    oov: list[OOVWord] = field(default_factory=list)


def candidate_view(lexeme: Lexeme, sense: Sense, pos_label: str, similarity: float | None = None) -> CandidateView:
    others = [s.gloss for s in lexeme.senses if s.sense_id != sense.sense_id]
    if lexeme.is_hub:
        also, more = others[:HUB_ALSO], max(len(others) - HUB_ALSO, 0)
    else:
        also, more = others, 0
    return CandidateView(lexeme.lexeme_id, lexeme.spelling, lexeme.pos_code, pos_label, sense.gloss, sense.qualifier,
                         lexeme.sense_count, also, more, similarity)


def _describe(c: CandidateView) -> str:
    text = f"{c.spelling} [{c.pos_label}] '{c.gloss}'"
    extras = []
    if c.similarity is not None:
        extras.append(f"meaning match {c.similarity:.2f}")
    if c.also:
        also = ", ".join(c.also) + (f", +{c.more} more" if c.more else "")
        extras.append(("hub word; " if c.more else "") + f"also: {also}")
    return text + (f" ({'; '.join(extras)})" if extras else "")


def format_entry(entry: RetrievedEntry) -> str:
    note = " [closest meaning, not an exact match]" if entry.match == "vector" else ""
    return f"- {entry.lemma}: " + "; ".join(_describe(c) for c in entry.candidates) + note


def retrieve(items: list[LookupItem], registry: LanguageRegistry, vector=None, threshold: float = 0.7,
             max_candidates: int = MAX_CANDIDATES) -> Retrieval:
    result = Retrieval()
    seen: set[str] = set()
    lexicon = registry.lexicon
    for item in items:
        if item.lemma in seen:
            continue
        seen.add(item.lemma)
        exact = lexicon.by_gloss.get(item.lemma, [])
        if exact:
            views = [candidate_view(lx, s, lexicon.pos_label(lx.pos_code)) for lx, s in exact[:max_candidates]]
            result.entries.append(RetrievedEntry(item.text, item.lemma, "exact", views))
            continue
        if item.pos == "PROPN":
            result.oov.append(handle_no_match(item.text, item.lemma, "name: keep as written"))
            continue
        if vector is None or item.pos not in VECTOR_POS:
            result.oov.append(handle_no_match(item.text, item.lemma, "no dictionary match"))
            continue
        hits = vector.search(query_text(item.lemma, item.pos), top=max_candidates)
        good = [h for h in hits if h.similarity >= threshold]
        if not good:
            best = f"; best vector match {hits[0].similarity:.2f} is below {threshold:.2f}" if hits else "; no vector match"
            result.oov.append(handle_no_match(item.text, item.lemma, "no dictionary match" + best))
            continue
        views = []
        for hit in good:
            lexeme = lexicon.lexemes.get(hit.lexeme_id)
            sense = next((s for s in lexeme.senses if s.sense_id == hit.sense_id), lexeme.senses[0]) if lexeme else None
            if lexeme and sense:
                views.append(candidate_view(lexeme, sense, lexicon.pos_label(lexeme.pos_code), hit.similarity))
            else:
                views.append(CandidateView(hit.lexeme_id, hit.spelling, hit.pos_code, lexicon.pos_label(hit.pos_code),
                                           hit.gloss, None, hit.sense_count, similarity=hit.similarity))
        result.entries.append(RetrievedEntry(item.text, item.lemma, "vector", views))
    return result
