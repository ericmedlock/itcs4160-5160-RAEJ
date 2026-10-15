"""The one settings block for the gold-set eval on Ollama's native /api/chat (both modes use it unchanged).

For another model (e.g. a Qwen run) change only `model` and `think` (Qwen takes true/false; gpt-oss takes
"low" | "medium" | "high").
"""

import os

RUN_CONFIG = {
    "base_url": os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1").removesuffix("/").removesuffix("/v1"),
    "model": "gpt-oss:20b",
    "think": "low",
    "keep_alive": "30m",
    "options": {"num_ctx": 49152, "num_predict": 4096, "temperature": 1.0, "top_p": 1.0, "seed": 42},
    "timeout_s": 600,
}
