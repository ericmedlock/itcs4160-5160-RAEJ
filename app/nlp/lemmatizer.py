import spacy

from app.models.schemas import ParsedSegment

_NLP = spacy.load("en_core_web_sm")

class LemmaNormalizer:

    def __init__(self):
        self.nlp = _NLP

    def segment(self, text: str) -> list[ParsedSegment]:
        doc = self.nlp(text)
        return [
            ParsedSegment(text=token.text, lemma=token.lemma_, part_of_speech = token.pos_, tag=token.tag_)
            for token in doc 
            if not token.is_punct and not token.is_space
        ]

    def normalize(self, text:str) -> list[str]:
        return [segment.lemma for segment in self.segment(text)]

    



    