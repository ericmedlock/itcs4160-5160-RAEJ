"""Ollama adapter: langchain_openai.ChatOpenAI against Ollama's OpenAI-compatible /v1 endpoint.

Verified (BUILD_LOG Gate 2) with Ollama 0.34 and gpt-oss:20b: /v1/chat/completions accepts reasoning_effort and
returns the reasoning in a separate `reasoning` field, exactly like LM Studio, so no native adapter is needed.
"""

from app.llm.lmstudio_adapter import LMStudioAdapter


class OllamaAdapter(LMStudioAdapter):
    provider = "ollama"
    label = "Ollama"
    env = "OLLAMA"
    default_base_url = "http://localhost:11434/v1"
    default_model = "gpt-oss:20b"
