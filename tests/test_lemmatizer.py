import pytest

from app.nlp.lemmatizer import LemmaNormalizer

pytestmark = pytest.mark.unit

normalizer = LemmaNormalizer()

def test_single_word():
    assert normalizer.normalize("running") == ["run"]

def test_empty_string():
    assert normalizer.normalize("") == []

def test_sentence():
    assert normalizer.normalize("The frog jumped to the lily pad")  == ["the", "frog", "jump", "to", "the", "lily", "pad"]

def test_phrasal_verb():
    assert normalizer.normalize("give up") == ["give", "up"]
 
def test_extra_whitespace_is_dropped():
    assert normalizer.normalize("give  up\n") == ["give", "up"]

def test_model_loaded_once():
    assert LemmaNormalizer().nlp is LemmaNormalizer().nlp

def test_segment_keeps_text_and_pos():
    segments = normalizer.segment("jumped")
    assert segments[0].text == "jumped"
    assert segments[0].lemma == "jump"
    assert segments[0].part_of_speech == "VERB"