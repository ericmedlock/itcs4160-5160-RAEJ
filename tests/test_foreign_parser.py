"""Tests for SCRUM-130: whole-word Yopowi parsing and reverse (target_to_en) retrieval."""

from contextlib import closing

import pytest

from app.controller import foreign_parser, router
from db.init_db import connect


def test_parse_strips_punctuation_lowercases_and_keeps_the_original_text():
    segments = foreign_parser.parse('Al kigch, "mba" gelub?! khablodi chu.')

    assert [s.text for s in segments] == ["Al", "kigch,", '"mba"', "gelub?!", "khablodi", "chu."]
    assert [s.lemma for s in segments] == ["al", "kigch", "mba", "gelub", "khablodi", "chu"]
    assert all(s.part_of_speech is None for s in segments)


def test_parse_drops_punctuation_only_tokens_and_handles_empty_text():
    assert [s.lemma for s in foreign_parser.parse("Ni ko ? ;")] == ["ni", "ko"]
    assert foreign_parser.parse("   ") == []


# --- reverse retrieval against the dictionary (read-only) ---------------------

def _retrieve(text):
    with closing(connect()) as conn, conn:
        return router.retrieve_foreign(foreign_parser.parse(text), "yopowi", conn)


def _spellings(ids):
    with closing(connect()) as conn, conn.cursor() as cur:
        cur.execute("SELECT lexeme_id, spelling FROM lexeme WHERE lexeme_id = ANY(%s)", (ids,))
        found = dict(cur.fetchall())
    return [found[i] for i in ids]


@pytest.mark.integration
def test_reverse_retrieval_finds_a_whole_word():
    ids, oov = _retrieve("Yald.")

    assert _spellings(ids) == ["yald"] and oov == []


@pytest.mark.integration
def test_reverse_retrieval_prefers_a_two_word_spelling():
    ids, oov = _retrieve("Lilts mbamb yald.")

    # "lilts mbamb" (eyelid) is one lexeme; "lilts" (lid) and "mbamb" (eye) are not looked up alone.
    assert _spellings(ids) == ["lilts mbamb", "yald"] and oov == []


@pytest.mark.integration
def test_reverse_retrieval_lists_unknown_words():
    ids, oov = _retrieve("Gelub yald.")

    assert _spellings(ids) == ["yald"]
    assert [(w.term, w.source) for w in oov] == [("gelub", "spelling")]


@pytest.mark.integration
def test_reverse_retrieval_returns_every_homograph():
    ids, oov = _retrieve("ka")

    assert len(ids) == 3 and set(_spellings(ids)) == {"ka"} and oov == []
