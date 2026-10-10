"""Semantic fallback for English words that are not in the dictionary (Postgres + pgvector).

Query = the HNSW-friendly pattern from RAEJ_Schema_Proposal.pdf Q5: an inner ORDER BY ... LIMIT 50
over sense_embedding, then MAX similarity per lexeme (never a sum), ties broken by fewer senses.
"""

import os
from dataclasses import dataclass

# 0.80 chosen from measurements (BUILD_LOG Phase 3): 10 unrelated probes topped out at 0.749-0.799, while
# 22 of 29 correct synonym matches scored >= 0.80. Below it a word stays OOV rather than risk a wrong meaning.
DEFAULT_THRESHOLD = float(os.environ.get("VECTOR_SIMILARITY_THRESHOLD", "0.80"))
SPACY_POS_LABELS = {"NOUN": "noun", "PROPN": "noun", "VERB": "verb", "ADJ": "adjective", "ADV": "adverb", "NUM": "numeral",
                    "PRON": "pronoun", "ADP": "preposition/postposition", "DET": "determiner"}

NEAREST_SQL = """
WITH nearest AS (
    SELECT sense_id, 1 - (embedding <=> %(q)s::vector) AS sim
    FROM sense_embedding
    WHERE model = %(model)s
    ORDER BY embedding <=> %(q)s::vector
    LIMIT %(k)s
)
SELECT DISTINCT ON (x.lexeme_id) x.lexeme_id, x.spelling, x.pos_code, x.sense_count, s.sense_id, s.gloss, n.sim
FROM nearest n
JOIN sense s USING (sense_id)
JOIN lexeme x USING (lexeme_id)
WHERE x.lang_id = %(lang)s
ORDER BY x.lexeme_id, n.sim DESC
"""


@dataclass
class VectorHit:
    lexeme_id: int
    spelling: str
    pos_code: str
    sense_count: int
    sense_id: int
    gloss: str
    similarity: float


def query_text(lemma: str, spacy_pos: str) -> str:
    """Same shape as the indexed documents ('verb: eat (...)'), so query and documents embed alike."""
    label = SPACY_POS_LABELS.get(spacy_pos)
    return f"{label}: {lemma}" if label else lemma


class PgVectorSearcher:
    def __init__(self, connect, embedder, lang_id: int, model: str | None = None, k: int = 50):
        self.connect, self.embedder, self.lang_id = connect, embedder, lang_id
        self.model = model or embedder.model
        self.k = k

    def search(self, text: str, top: int = 5) -> list[VectorHit]:
        vector = self.embedder.embed_documents([text])[0]
        literal = "[" + ",".join(map(repr, vector)) + "]"
        conn = self.connect()
        try:
            with conn.cursor() as cur:
                cur.execute(NEAREST_SQL, {"q": literal, "model": self.model, "k": self.k, "lang": self.lang_id})
                hits = [VectorHit(*row) for row in cur.fetchall()]
        finally:
            conn.close()
        hits.sort(key=lambda h: (-h.similarity, h.sense_count))
        return hits[:top]

    def count(self) -> int:
        conn = self.connect()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM sense_embedding se JOIN sense s USING (sense_id) JOIN lexeme x USING (lexeme_id) "
                            "WHERE se.model = %s AND x.lang_id = %s", (self.model, self.lang_id))
                return cur.fetchone()[0]
        finally:
            conn.close()
