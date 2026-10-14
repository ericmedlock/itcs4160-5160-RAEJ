"""Test doubles. Not selectable as providers in the app."""

import hashlib
import json


class FakeEmbedder:
    """Deterministic 768-d vectors derived from the text hash."""

    model = "fake-embed"

    def __init__(self, dim: int = 768):
        self.dim = dim
        self.calls: list[list[str]] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        vectors = []
        for text in texts:
            digest = hashlib.sha256(text.encode()).digest()
            vectors.append([(digest[i % len(digest)] - 128) / 128.0 for i in range(self.dim)])
        return vectors


class FakeLLM:
    """Returns canned responses in order and records every prompt."""

    def __init__(self, responses: list[str] | None = None, error: Exception | None = None):
        self.responses = list(responses or [])
        self.error = error
        self.prompts: list = []
        self.model = "fake-llm"

    def generate(self, prompt, **kwargs) -> str:
        self.prompts.append(prompt)
        if self.error:
            raise self.error
        if not self.responses:
            return json.dumps({"translation": "", "notes": "no canned response left"})
        return self.responses.pop(0)

    def embed(self, text: str) -> list[float]:
        return FakeEmbedder().embed_documents([text])[0]


class StaticGrammarSource:
    """In-memory grammar for unit tests. The app reads grammar from Postgres on every request (app.grammar.SqlGrammarSource)."""

    def __init__(self, grammar):
        self._grammar = grammar

    def rules_for(self, tag_groups):
        return self._grammar.rules_for(tag_groups)

    def grammar(self):
        return self._grammar
