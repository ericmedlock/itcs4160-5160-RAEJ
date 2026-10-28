import math
import os
from dataclasses import dataclass

import requests
from dotenv import load_dotenv


# Nomic requires different instructions for stored documents and searches.
DOCUMENT_PREFIX = "search_document: "
QUERY_PREFIX = "search_query: "

# The backlog requires 768 numbers per vector.
DIMENSIONS = 768


def check_unprefixed_text(text):
    # Receive ordinary text without a Nomic task prefix.
    # The embedding methods add the appropriate prefix themselves.
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Embedding input must be nonempty text")

    # Reject an existing prefix so it cannot be added twice.
    if text.lstrip().startswith(("search_document:", "search_query:")):
        raise ValueError(
            "Pass unprefixed text; the embedder adds the task prefix"
        )

    return text


def validate_vector(vector, model):
    # Receive a vector returned by the server.
    # Reject a response from a model producing the wrong number of dimensions.
    if not isinstance(vector, list) or len(vector) != DIMENSIONS:
        raise ValueError(
            f"{model}: expected {DIMENSIONS} coordinates"
        )

    # Reject text, True/False, infinity, and NaN.
    if any(
        isinstance(number, bool)
        or not isinstance(number, (int, float))
        or not math.isfinite(number)
        for number in vector
    ):
        raise ValueError(
            f"{model}: coordinates must be finite numbers"
        )

    # A vector containing only zeros has no direction for cosine similarity.
    if not any(vector):
        raise ValueError(
            f"{model}: a zero vector has no cosine direction"
        )

    return [float(number) for number in vector]


def vector_literal(vector):
    # Convert validated numbers into the format accepted by pgvector.
    # Example: "[0.12,-0.34,0.56,...]"
    #
    # This string is passed as a SQL parameter and converted with ::vector.
    checked = validate_vector(vector, "SQL vector")

    return "[" + ",".join(str(number) for number in checked) + "]"


@dataclass(frozen=True)
class EmbedSettings:
    # Hold the configuration needed to contact the embedding server.
    # frozen=True prevents accidental changes after this object is created.
    provider: str
    base_url: str
    model: str
    api_key: str = ""

    @property
    def model_key(self):
        # Identify the provider and exact model that produced the vectors.
        # Both database writes and searches use this same value.
        #
        # Examples:
        # lmstudio/text-embedding-nomic-embed-text-v1.5
        # ollama/nomic-embed-text
        return f"{self.provider}/{self.model}"

    @classmethod
    def from_env(cls):
        # Read settings from your private .env file.
        load_dotenv()

        provider = os.getenv(
            "EMBED_PROVIDER", "lmstudio"
        ).strip().lower()

        # Provider-specific differences are limited to default settings.
        # Both providers use the same HTTP request code.
        defaults = {
            "lmstudio": (
                os.getenv(
                    "LMSTUDIO_BASE_URL",
                    "http://localhost:1234/v1",
                ),
                "text-embedding-nomic-embed-text-v1.5",
                os.getenv("LMSTUDIO_API_KEY", ""),
            ),
            "ollama": (
                "http://localhost:11434/v1",
                "nomic-embed-text",
                "",
            ),
        }

        if provider not in defaults:
            raise ValueError(
                "EMBED_PROVIDER must be lmstudio or ollama"
            )

        url, model, key = defaults[provider]

        # Explicit EMBED_* settings override the provider defaults.
        base_url = os.getenv(
            "EMBED_BASE_URL", url
        ).rstrip("/")

        model = os.getenv(
            "EMBED_MODEL", model
        ).strip()

        if not base_url.endswith("/v1") or not model:
            raise ValueError(
                "Set EMBED_BASE_URL ending /v1 and a nonempty EMBED_MODEL"
            )

        # LM Studio reuses your existing LMSTUDIO_API_KEY by default.
        # Local Ollama defaults to no key.
        # EMBED_API_KEY is an optional override, not a required new setting.
        return cls(
            provider,
            base_url,
            model,
            os.getenv("EMBED_API_KEY", key),
        )


class Embedder:
    # Send text to the configured server and return its embedding vectors.

    def __init__(self, settings=None, session=None):
        self.settings = settings or EmbedSettings.from_env()

        # A session sends HTTP requests.
        # Tests can supply a fake session without contacting a real server.
        self.session = session or requests.Session()

        self.model_key = self.settings.model_key

    def _request(self, texts):
        # Receive a list of strings that already have their task prefixes.
        headers = {"Content-Type": "application/json"}

        if self.settings.api_key:
            headers["Authorization"] = (
                f"Bearer {self.settings.api_key}"
            )

        try:
            response = self.session.post(
                # Both providers implement this endpoint.
                self.settings.base_url + "/embeddings",
                headers=headers,
                json={
                    "model": self.settings.model,
                    "input": texts,
                },
                timeout=(10, 120),
            )

            # Raise an exception for unsuccessful HTTP responses.
            response.raise_for_status()

        except requests.RequestException:
            # Do not expose credentials or server response bodies.
            raise RuntimeError(
                f"Embedding request failed for {self.model_key}. "
                "Check the server, credentials, and that the embedding "
                "model is loaded/pulled. Committed batches remain saved; "
                "rerun after fixing the connection."
            ) from None

        try:
            # Expected response:
            # {"data": [{"index": 0, "embedding": [...]}, ...]}
            items = response.json()["data"]

            indices = [item["index"] for item in items]

            if any(type(index) is not int for index in indices):
                raise ValueError("Invalid index type")

            # Require one result for every input with no duplicate indices.
            if sorted(indices) != list(range(len(texts))):
                raise ValueError(
                    "Missing, duplicate, or out-of-range indices"
                )

            # Servers may return records out of order.
            # Restore input order so each vector stays with its own text.
            items = sorted(
                items,
                key=lambda item: item["index"],
            )

            return [
                validate_vector(
                    item["embedding"],
                    self.model_key,
                )
                for item in items
            ]

        except (KeyError, TypeError, ValueError, OverflowError):
            raise ValueError(
                f"{self.model_key}: malformed response or invalid 768-d vector"
            ) from None

    def embed_documents(self, texts):
        # Receive ordinary document strings and return one vector per string.
        # Validate all inputs before sending any requests.
        prepared = [
            DOCUMENT_PREFIX + check_unprefixed_text(text)
            for text in texts
        ]

        vectors = []

        # Send at most 64 documents in a single request.
        for start in range(0, len(prepared), 64):
            batch = prepared[start:start + 64]
            vectors.extend(self._request(batch))

        return vectors

    def embed_query(self, text):
        # Receive one English search and add the required query prefix.
        prepared = QUERY_PREFIX + check_unprefixed_text(text)

        # _request returns a list of vectors.
        # There is only one query, so return its first vector.
        return self._request([prepared])[0]