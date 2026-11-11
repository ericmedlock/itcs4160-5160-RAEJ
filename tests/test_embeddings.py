import copy
from types import SimpleNamespace

import pytest
import requests

from app.ingestion.embedder import Embedder, EmbedSettings
from app.ingestion.embed_and_index import embed_and_index
from app.services import vector_service


def vector(number=1):
    # Produce a valid test vector without calling Nomic.
    return [float(number)] + [0.0] * 767


class Response:
    # Simulate the parts of a requests response used by Embedder.

    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return {"data": self.data}


class HTTP:
    # Capture requests and return either valid or deliberately malformed data.

    def __init__(self, malformed=None):
        self.calls = []
        self.malformed = malformed

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))

        if self.malformed is not None:
            return Response(self.malformed)

        # Reverse the records to check that Embedder restores input order.
        return Response([
            {
                "index": index,
                "embedding": vector(index + 1),
            }
            for index in reversed(
                range(len(kwargs["json"]["input"]))
            )
        ])


class FakeEmbedder:
    # Replace the real model for indexing and lookup tests.

    def __init__(
        self,
        model_key="ollama/nomic-embed-text",
        fail_call=None,
    ):
        self.model_key = model_key
        self.calls = []
        self.fail_call = fail_call

    def embed_documents(self, texts):
        self.calls.append(texts)

        if len(self.calls) == self.fail_call:
            raise RuntimeError("Server stopped")

        return [vector() for _ in texts]

    def embed_query(self, text):
        self.calls.append(text)
        return vector()


class Cursor:
    # Simulate the database operations used by indexing and vector lookup.

    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def execute(self, sql, params=None):
        self.conn.queries.append((sql, params))

        if "SET LOCAL hnsw.ef_search" in sql:
            return

        if "LEFT JOIN sense_embedding" in sql:
            model, lang = params

            self.result = [
                (
                    sense_id,
                    gloss,
                    label,
                    self.conn.stored.get(
                        (sense_id, model),
                        (None,),
                    )[0],
                )
                for sense_id, gloss, label in self.conn.senses
            ]

        elif "INSERT INTO sense_embedding" in sql:
            sense_id, model, text, values = params
            self.conn.stored[(sense_id, model)] = (
                text,
                values,
            )

        elif "1 - (e.embedding" in sql:
            self.result = self.conn.search_rows

        else:
            raise AssertionError("Unexpected SQL")

    def fetchall(self):
        return self.result


class DB:
    # Model stored state and transaction rollback.
    # This checks application logic, not PostgreSQL's SQL parser.

    autocommit = False

    def __init__(self):
        self.senses = [
            (1, "button (pushbutton)", "noun"),
            (2, "eat", "verb"),
        ]

        self.stored = {}
        self.queries = []
        self.search_rows = []

    def cursor(self, **kwargs):
        return Cursor(self)

    def __enter__(self):
        self.snapshot = copy.deepcopy(self.stored)
        return self

    def __exit__(self, error_type, *args):
        if error_type:
            self.stored = self.snapshot


@pytest.mark.parametrize(
    "provider,model",
    [
        ("lmstudio", "text-embedding-nomic-embed-text-v1.5"),
        ("ollama", "nomic-embed-text"),
    ],
)
def test_provider_defaults_and_exact_identity(
    monkeypatch,
    provider,
    model,
):
    # Prevent your real .env from affecting this configuration test.
    monkeypatch.setattr(
        "app.ingestion.embedder.load_dotenv",
        lambda: None,
    )

    for key in (
        "EMBED_BASE_URL",
        "EMBED_MODEL",
        "EMBED_API_KEY",
        "LMSTUDIO_API_KEY",
    ):
        monkeypatch.delenv(key, raising=False)

    monkeypatch.setenv("EMBED_PROVIDER", provider)

    settings = EmbedSettings.from_env()

    assert settings.model == model
    assert settings.model_key == f"{provider}/{model}"
    assert settings.api_key == ""


def test_env_overrides_and_existing_lmstudio_key(monkeypatch):
    monkeypatch.setattr(
        "app.ingestion.embedder.load_dotenv",
        lambda: None,
    )

    monkeypatch.setenv("EMBED_PROVIDER", "lmstudio")
    monkeypatch.setenv(
        "EMBED_BASE_URL",
        "https://example.test/v1/",
    )
    monkeypatch.setenv("EMBED_MODEL", "custom-build")
    monkeypatch.setenv("LMSTUDIO_API_KEY", "fake-test-key")
    monkeypatch.delenv("EMBED_API_KEY", raising=False)

    settings = EmbedSettings.from_env()

    assert settings.base_url == "https://example.test/v1"
    assert settings.model == "custom-build"
    assert settings.api_key == "fake-test-key"


def test_prefixes_response_reordering_and_query():
    http = HTTP()

    client = Embedder(
        EmbedSettings(
            "ollama",
            "http://localhost:11434/v1",
            "nomic-embed-text",
        ),
        http,
    )

    result = client.embed_documents([
        "button [noun]",
        "eat [verb]",
    ])

    assert [item[0] for item in result] == [1, 2]

    url, kwargs = http.calls[0]

    assert url.endswith("/v1/embeddings")
    assert kwargs["json"]["input"] == [
        "search_document: button [noun]",
        "search_document: eat [verb]",
    ]

    assert "Authorization" not in kwargs["headers"]

    assert client.embed_query("eat") == vector()

    assert http.calls[-1][1]["json"]["input"] == [
        "search_query: eat"
    ]


def test_batches_of_64():
    http = HTTP()

    client = Embedder(
        EmbedSettings(
            "lmstudio",
            "https://example.test/v1",
            "nomic",
            "fake",
        ),
        http,
    )

    assert len(client.embed_documents(["meaning"] * 65)) == 65

    assert [
        len(call[1]["json"]["input"])
        for call in http.calls
    ] == [64, 1]

    assert http.calls[0][1]["headers"]["Authorization"] == (
        "Bearer fake"
    )


@pytest.mark.parametrize(
    "text",
    [
        "search_document: eat",
        "search_query: eat",
        "",
        "  ",
    ],
)
def test_bad_input_never_sent(text):
    http = HTTP()

    client = Embedder(
        EmbedSettings(
            "ollama",
            "http://localhost:11434/v1",
            "nomic",
        ),
        http,
    )

    with pytest.raises(ValueError):
        client.embed_documents([text])

    assert not http.calls


@pytest.mark.parametrize(
    "data",
    [
        [
            {"index": 0, "embedding": vector()},
            {"index": 0, "embedding": vector()},
        ],
        [{"index": 2, "embedding": vector()}],
        [{"index": 0, "embedding": [1.0]}],
        [{"index": 0, "embedding": [0.0] * 768}],
        [{"index": 0, "embedding": [float("nan")] * 768}],
    ],
)
def test_bad_server_response_rejected(data):
    client = Embedder(
        EmbedSettings(
            "ollama",
            "http://localhost:11434/v1",
            "nomic",
        ),
        HTTP(data),
    )

    with pytest.raises(ValueError):
        client.embed_documents(["eat"])


def test_connection_error_has_actionable_safe_message():
    class BrokenHTTP:
        def post(self, *args, **kwargs):
            raise requests.ConnectionError(
                "sensitive response detail"
            )

    client = Embedder(
        EmbedSettings(
            "lmstudio",
            "https://example.test/v1",
            "nomic",
        ),
        BrokenHTTP(),
    )

    with pytest.raises(
        RuntimeError,
        match="loaded/pulled",
    ) as error:
        client.embed_query("eat")

    assert "sensitive" not in str(error.value)


def test_first_run_second_run_changed_sense_and_other_model():
    conn = DB()
    fake = FakeEmbedder()

    first = embed_and_index(conn, "yopowi", fake)

    assert (
        first["embedded"],
        first["updated"],
        first["unchanged"],
    ) == (2, 0, 0)

    assert conn.stored[(1, fake.model_key)][0] == (
        "search_document: button (pushbutton) [noun]"
    )

    assert fake.calls[0] == [
        "button (pushbutton) [noun]",
        "eat [verb]",
    ]

    fake.calls.clear()

    second = embed_and_index(conn, "yopowi", fake)

    # An unchanged second run must make no model requests.
    assert second["unchanged"] == 2
    assert second["embedded"] == 0
    assert not fake.calls

    # Changing one meaning should update only its embedding.
    conn.senses[0] = (1, "press button", "noun")

    third = embed_and_index(conn, "yopowi", fake)

    assert third["updated"] == 1
    assert third["unchanged"] == 1

    # Another provider/model should receive separate rows.
    other = FakeEmbedder(
        "lmstudio/text-embedding-nomic-embed-text-v1.5"
    )

    assert embed_and_index(
        conn,
        "yopowi",
        other,
    )["embedded"] == 2

    assert len(conn.stored) == 4


def test_resume_after_later_batch_failure():
    conn = DB()

    with pytest.raises(RuntimeError):
        embed_and_index(
            conn,
            "yopowi",
            FakeEmbedder(fail_call=2),
            batch_size=1,
        )

    # The first batch remains saved after the second request fails.
    assert len(conn.stored) == 1

    report = embed_and_index(
        conn,
        "yopowi",
        FakeEmbedder(),
        batch_size=1,
    )

    assert report["unchanged"] == 1
    assert report["embedded"] == 1


def row(sense_id, lexeme_id, count, score):
    # Build one simulated sense-level search result.
    return {
        "sense_id": sense_id,
        "lexeme_id": lexeme_id,
        "spelling": f"word{lexeme_id}",
        "pos_code": "v",
        "gloss": "meaning",
        "sense_count": count,
        "source": "supplement",
        "score": score,
    }


def test_one_word_best_sense_and_specificity_ties():
    rows = [
        row(1, 10, 29, 0.8),
        row(2, 10, 29, 0.9),
        row(3, 20, 1, 0.9),
    ]

    result = vector_service.collapse_candidates(rows, 10)

    # Word 20 wins the tied score because it has fewer meanings.
    assert [candidate.lexeme_id for candidate in result] == [20, 10]

    # Word 10 appears once, represented by its best-scoring sense.
    assert result[1].sense_id == 2


def test_exact_match_skips_embedding_and_threshold(monkeypatch):
    word = SimpleNamespace(
        lexeme_id=10,
        spelling="kult",
        pos_code="v",
        sense_count=29,
        source="vulgar",
    )

    sense = SimpleNamespace(
        sense_id=1,
        gloss="eat",
    )

    monkeypatch.setattr(
        vector_service,
        "lookup_by_gloss",
        lambda *args, **kwargs: [(word, sense)],
    )

    fake = FakeEmbedder()

    # Exact-match-only path (SCRUM-124: with fill on, one exact match and
    # top_k=5 would fill from the vector search; see the fill tests below).
    result = vector_service.semantic_search(
        "eat",
        lang="yopowi",
        conn=DB(),
        embedder=fake,
        fill_with_vectors=False,
    )

    assert result[0].score == 1
    assert not fake.calls


def test_vector_path_filters_model_and_applies_threshold(monkeypatch):
    # Force an exact-match miss so the vector path executes.
    monkeypatch.setattr(
        vector_service,
        "lookup_by_gloss",
        lambda *args, **kwargs: [],
    )

    conn = DB()
    fake = FakeEmbedder()

    conn.search_rows = [
        row(1, 10, 29, 0.7),
        row(2, 20, 1, 0.7),
    ]

    result = vector_service.semantic_search(
        "consume",
        lang="yopowi",
        conn=conn,
        embedder=fake,
        threshold=0.6,
    )

    assert result[0].lexeme_id == 20

    sql, parameters = conn.queries[-1]

    assert parameters[1:3] == (
        "yopowi",
        fake.model_key,
    )

    # Default top_k=5 means the query requests 15 nearest senses.
    assert parameters[-1] == 15
    assert "ORDER BY e.embedding <=>" in sql
    assert "e.model = %s" in sql

    assert any(
        "SET LOCAL hnsw.ef_search = 100" in command
        for command, _ in conn.queries
    )

    assert vector_service.semantic_search(
        "consume",
        lang="yopowi",
        conn=conn,
        embedder=fake,
        threshold=0.8,
    ) == []


def test_vector_path_returns_up_to_k_ranked_words(monkeypatch):
    monkeypatch.setattr(
        vector_service,
        "lookup_by_gloss",
        lambda *args, **kwargs: [],
    )

    conn = DB()

    conn.search_rows = [
        row(1, 10, 29, 0.90),
        row(2, 10, 29, 0.85),   # Second sense of word 10: collapsed away.
        row(3, 20, 1, 0.90),    # Ties word 10, fewer senses: ranks first.
        row(4, 30, 2, 0.80),
        row(5, 40, 3, 0.75),
        row(6, 50, 1, 0.70),
        row(7, 60, 1, 0.65),    # Sixth word: cut by the default k=5.
    ]

    result = vector_service.semantic_search(
        "eat",
        lang="yopowi",
        conn=conn,
        embedder=FakeEmbedder(),
        threshold=-1.0,
        vector_only=True,
    )

    assert [candidate.lexeme_id for candidate in result] == [20, 10, 30, 40, 50]


def test_k_1_returns_single_best_word(monkeypatch):
    monkeypatch.setattr(
        vector_service,
        "lookup_by_gloss",
        lambda *args, **kwargs: [],
    )

    conn = DB()

    conn.search_rows = [
        row(1, 10, 29, 0.9),
        row(2, 20, 1, 0.9),
    ]

    result = vector_service.semantic_search(
        "eat",
        lang="yopowi",
        conn=conn,
        embedder=FakeEmbedder(),
        threshold=-1.0,
        top_k=1,
    )

    assert [candidate.lexeme_id for candidate in result] == [20]


# --- SCRUM-133: no exact match, every candidate must clear the threshold -----

def test_vector_path_drops_candidates_below_the_threshold(monkeypatch):
    # The "automobile" case from the SCRUM-126 smoke test.
    result, _, _ = fill_search(monkeypatch, [], [
        row(1, 10, 1, 0.738), row(2, 20, 1, 0.721), row(3, 30, 1, 0.671),
    ], threshold=0.68)

    assert [c.lexeme_id for c in result] == [10, 20]


def test_vector_path_best_only_passes(monkeypatch):
    result, _, _ = fill_search(monkeypatch, [], [
        row(1, 10, 1, 0.75), row(2, 20, 1, 0.60), row(3, 30, 1, 0.50),
    ], threshold=0.68)

    assert [c.lexeme_id for c in result] == [10]


def test_exact_matches_carry_qualifier_and_respect_k(monkeypatch):
    def exact(lexeme_id, spelling, count, qualifier=None):
        word = SimpleNamespace(
            lexeme_id=lexeme_id,
            spelling=spelling,
            pos_code="v",
            sense_count=count,
            source="vulgar",
        )

        sense = SimpleNamespace(
            sense_id=lexeme_id * 10,
            gloss="eat",
            qualifier=qualifier,
        )

        return word, sense

    monkeypatch.setattr(
        vector_service,
        "lookup_by_gloss",
        lambda *args, **kwargs: [
            exact(10, "kult", 29),
            exact(20, "khipkhe", 1, qualifier="food"),
            exact(30, "other", 5),
        ],
    )

    fake = FakeEmbedder()

    result = vector_service.semantic_search(
        "eat",
        lang="yopowi",
        conn=DB(),
        embedder=fake,
        top_k=2,
    )

    # All score 1.0, so fewer senses ranks first; k=2 cuts the third word.
    assert [candidate.spelling for candidate in result] == ["khipkhe", "other"]
    assert result[0].qualifier == "food"
    assert not fake.calls




# --- SCRUM-124: fill top_k from the vector search after exact matches -------

def exact_match(lexeme_id, spelling, count=1):
    word = SimpleNamespace(lexeme_id=lexeme_id, spelling=spelling, pos_code="v",
                           sense_count=count, source="vulgar")
    return word, SimpleNamespace(sense_id=lexeme_id * 10, gloss="eat", qualifier=None)


def fill_search(monkeypatch, exact, search_rows, **kwargs):
    """semantic_search("eat") with the given exact matches and vector rows."""
    monkeypatch.setattr(vector_service, "lookup_by_gloss", lambda *args, **kw: exact)
    conn, fake = DB(), FakeEmbedder()
    conn.search_rows = search_rows
    result = vector_service.semantic_search("eat", lang="yopowi", conn=conn, embedder=fake, **kwargs)
    return result, fake, conn


def test_exact_match_first_then_vector_fill_up_to_k(monkeypatch):
    result, fake, conn = fill_search(monkeypatch, [exact_match(10, "kult", 29)], [
        row(1, 20, 1, 0.80), row(2, 30, 2, 0.75), row(3, 40, 3, 0.72),
        row(4, 50, 1, 0.71), row(5, 60, 1, 0.70),
    ], threshold=0.69)

    assert [c.lexeme_id for c in result] == [10, 20, 30, 40, 50]  # exactly k=5
    assert result[0].score == 1.0
    assert len(fake.calls) == 1
    # Enough nearby senses for k words after removing the exact matches.
    assert conn.queries[-1][1][-1] == (5 + 1) * 3


def test_fill_leaves_out_candidates_below_the_threshold(monkeypatch):
    result, _, _ = fill_search(monkeypatch, [exact_match(10, "kult")], [
        row(1, 20, 1, 0.80), row(2, 30, 1, 0.68), row(3, 40, 1, 0.50),
    ], threshold=0.69)

    assert [c.lexeme_id for c in result] == [10, 20]  # shorter than k


def test_exact_matches_are_kept_even_if_no_fill_passes(monkeypatch):
    result, _, _ = fill_search(monkeypatch, [exact_match(10, "kult")], [row(1, 20, 1, 0.30)], threshold=0.69)

    assert [c.lexeme_id for c in result] == [10]


def test_fill_has_no_duplicate_lexemes_and_ranks_by_score(monkeypatch):
    result, _, _ = fill_search(monkeypatch, [exact_match(10, "kult", 29), exact_match(20, "khipkhe")], [
        row(1, 10, 29, 0.95),   # exact match again via the vector path: skipped
        row(2, 30, 4, 0.71),
        row(3, 20, 1, 0.90),    # exact match again: skipped
        row(4, 40, 2, 0.85),
        row(5, 50, 1, 0.71),    # ties word 30, fewer senses: ranks first
        row(6, 40, 2, 0.80),    # second sense of word 40: collapsed away
    ], threshold=0.69)

    ids = [c.lexeme_id for c in result]
    assert ids == [20, 10, 40, 50, 30]
    assert len(ids) == len(set(ids))
    assert [c.score for c in result[2:]] == sorted((c.score for c in result[2:]), reverse=True)


def test_exact_matches_filling_k_skip_the_embedder(monkeypatch):
    result, fake, _ = fill_search(monkeypatch, [exact_match(i, f"w{i}") for i in (10, 20, 30)],
                                  [row(1, 40, 1, 0.99)], top_k=3)

    assert [c.lexeme_id for c in result] == [10, 20, 30]
    assert not fake.calls


def test_fill_off_matches_todays_exact_only_output(monkeypatch):
    exact = [exact_match(10, "kult", 29), exact_match(20, "khipkhe")]
    monkeypatch.delenv("SIMILARITY_THRESHOLD", raising=False)  # no threshold needed
    off, fake, _ = fill_search(monkeypatch, exact, [row(1, 30, 1, 0.99)], fill_with_vectors=False)

    assert off == vector_service.collapse_candidates(
        [{"sense_id": w.lexeme_id * 10, "lexeme_id": w.lexeme_id, "spelling": w.spelling, "pos_code": "v",
          "gloss": "eat", "sense_count": w.sense_count, "source": "vulgar", "score": 1.0, "qualifier": None}
         for w, _ in exact], 5)
    assert not fake.calls


def test_k_1_with_an_exact_match_is_unchanged(monkeypatch):
    result, fake, _ = fill_search(monkeypatch, [exact_match(10, "kult")], [row(1, 20, 1, 0.99)], top_k=1)

    assert [c.lexeme_id for c in result] == [10]
    assert not fake.calls


def test_filled_candidates_carry_their_qualifier(monkeypatch):
    result, _, _ = fill_search(monkeypatch, [exact_match(10, "kult")], [
        {**row(1, 20, 1, 0.80), "qualifier": "a meal"},
        {**row(2, 30, 1, 0.75), "qualifier": None},
    ], threshold=0.69)

    assert [(c.lexeme_id, c.qualifier) for c in result] == [(10, None), (20, "a meal"), (30, None)]
