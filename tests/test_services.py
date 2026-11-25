"""Tests for app.services: dictionary, vector, and grammar query interfaces."""


def test_dictionary_service_returns_none_on_miss() -> None:
    """TODO: assert dictionary_service.get_entry_by_id() returns None for an unknown ID."""
    pass  # TODO: implement


def test_vector_service_semantic_search_returns_ranked_results() -> None:
    """TODO: assert vector_service.semantic_search() returns results ordered by similarity."""
    pass  # TODO: implement


def test_grammar_service_two_query_types() -> None:
    """TODO: assert grammar_service exposes both morphology and grammar-rule queries."""
    pass  # TODO: implement


def test_dictionary_search_by_word_normalizes_and_maps_rows(monkeypatch) -> None:
    from app import db
    from app.services import dictionary_service

    calls = []

    def fake_fetch_all(query, params):
        calls.append((query, params))
        return [(7, 11, "yopowi", "yald", "jald", "n", "water", None)]

    monkeypatch.setattr(db, "fetch_all", fake_fetch_all)
    entries = dictionary_service.search_by_word("  Water ", "yopowi")

    assert calls == [(dictionary_service.SEARCH_SQL, ("yopowi", "water"))]
    assert [e.model_dump() for e in entries] == [{
        "lexeme_id": 7, "sense_id": 11, "lang": "yopowi", "spelling": "yald",
        "ipa": "jald", "pos_code": "n", "gloss_norm": "water", "qualifier": None,
    }]


def test_dictionary_get_all_lexemes_maps_rows(monkeypatch) -> None:
    from app import db
    from app.services import dictionary_service

    calls = []

    def fake_fetch_all(query, params):
        calls.append((query, params))
        return [(7, 1, "yald", "jald", "n", "water", 1, False, False, "vulgar", "abc")]

    monkeypatch.setattr(db, "fetch_all", fake_fetch_all)
    lexemes = dictionary_service.get_all_lexemes("yopowi")

    assert calls == [(dictionary_service.ALL_LEXEMES_SQL, ("yopowi",))]
    assert [x.model_dump() for x in lexemes] == [{
        "lexeme_id": 7, "lang_id": 1, "spelling": "yald", "ipa": "jald", "pos_code": "n",
        "raw_english": "water", "sense_count": 1, "is_polysemous_hub": False,
        "is_derived": False, "source": "vulgar", "source_row_hash": "abc",
    }]


def test_dictionary_get_lexemes_by_ids_passes_ids_as_array(monkeypatch) -> None:
    from app import db
    from app.services import dictionary_service

    calls = []

    def fake_fetch_all(query, params):
        calls.append((query, params))
        return [(7, 1, "yald", "jald", "n", "water", 1, False, False, "vulgar", "abc")]

    monkeypatch.setattr(db, "fetch_all", fake_fetch_all)
    lexemes = dictionary_service.get_lexemes_by_ids((7, 9), "yopowi")

    assert calls == [(dictionary_service.LEXEMES_BY_IDS_SQL, ("yopowi", [7, 9]))]
    assert [(x.lexeme_id, x.raw_english) for x in lexemes] == [(7, "water")]


def test_dictionary_get_lang_name_and_unknown_lang(monkeypatch) -> None:
    import pytest

    from app import db
    from app.services import dictionary_service

    monkeypatch.setattr(db, "fetch_all", lambda query, params: [("Yopowi",)] if params == ("yopowi",) else [])

    assert dictionary_service.get_lang_name("yopowi") == "Yopowi"
    with pytest.raises(ValueError):
        dictionary_service.get_lang_name("klingon")


def test_grammar_connection_drops_dead_pooled_connections(monkeypatch) -> None:
    """Nov 25: after a Postgres restart the pool handed out dead connections, so translations failed
    while /health was green. Each dead one is now closed and replaced before use."""
    import psycopg2
    from app.services import grammar_service

    class Conn:
        def __init__(self, alive):
            self.alive = alive

        def cursor(self):
            conn = self

            class Cursor:
                def __enter__(self):
                    return self

                def __exit__(self, *exc):
                    return False

                def execute(self, query):
                    if not conn.alive:
                        raise psycopg2.OperationalError("server closed the connection unexpectedly")
            return Cursor()

        def rollback(self):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    class Pool:
        maxconn = 5

        def __init__(self):
            self.idle = [Conn(False), Conn(False)]  # two left over from before the restart
            self.closed = []
            self.returned = []

        def getconn(self):
            return self.idle.pop(0) if self.idle else Conn(True)

        def putconn(self, conn, close=False):
            (self.closed if close else self.returned).append(conn)

    pool = Pool()
    monkeypatch.setattr(grammar_service, "get_pool", lambda: pool)
    with grammar_service.grammar_connection() as conn:
        assert conn.alive
    assert len(pool.closed) == 2 and pool.returned == [conn]
