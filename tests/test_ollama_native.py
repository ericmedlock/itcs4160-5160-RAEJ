"""Ollama native /api/chat client used by the gold-set eval (think, num_ctx, token guard, per-call stats)."""

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.llm.ollama_native import ContextOverflowError, OllamaNativeClient, ReasoningExhaustedError, count_prompt_tokens
from evaluation.gold_config import RUN_CONFIG

pytestmark = pytest.mark.unit

MESSAGES = [SystemMessage("You translate."), HumanMessage("English: I eat bread.")]


def ok_response(content='{"translation": "kid chakhipkhe ngahki", "notes": ""}', done_reason="stop", thinking="short plan"):
    return {"model": "gpt-oss:20b", "message": {"role": "assistant", "content": content, "thinking": thinking},
            "done": True, "done_reason": done_reason, "prompt_eval_count": 123, "eval_count": 45,
            "prompt_eval_duration": 1_000_000, "total_duration": 9_000_000}


class FakePost:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def __call__(self, url, json, timeout):
        self.calls.append({"url": url, "json": json, "timeout": timeout})
        return self.responses.pop(0)


def client(post, **overrides):
    return OllamaNativeClient({**RUN_CONFIG, **overrides}, post=post)


def test_run_config_is_one_block_with_the_requested_settings():
    assert RUN_CONFIG["model"] == "gpt-oss:20b" and RUN_CONFIG["think"] == "low" and RUN_CONFIG["keep_alive"] == "30m"
    assert RUN_CONFIG["options"] == {"num_ctx": 49152, "num_predict": 4096, "temperature": 1.0, "top_p": 1.0, "seed": 42}
    assert RUN_CONFIG["timeout_s"] == 600
    assert RUN_CONFIG["base_url"].endswith(":11434")


def test_request_uses_native_api_chat_with_think_keep_alive_and_options():
    post = FakePost(ok_response())
    llm = client(post)
    assert llm.generate(MESSAGES + [AIMessage("x"), HumanMessage("again")]) == '{"translation": "kid chakhipkhe ngahki", "notes": ""}'
    call = post.calls[0]
    assert call["url"] == RUN_CONFIG["base_url"] + "/api/chat" and call["timeout"] == 600
    body = call["json"]
    assert body["model"] == "gpt-oss:20b" and body["think"] == "low" and body["keep_alive"] == "30m" and body["stream"] is False
    assert body["options"] == RUN_CONFIG["options"]
    assert [m["role"] for m in body["messages"]] == ["system", "user", "assistant", "user"]
    assert llm.model == "gpt-oss:20b"


def test_per_call_stats_are_recorded_and_answer_comes_from_content_only():
    post = FakePost(ok_response(thinking="t" * 50))
    llm = client(post)
    llm.generate(MESSAGES)
    stats = llm.calls[-1]
    assert stats["prompt_tokens"] == count_prompt_tokens(MESSAGES)
    assert {k: stats[k] for k in ("prompt_eval_count", "eval_count", "done_reason", "thinking_len", "content_len",
                                  "prompt_eval_duration", "total_duration", "parse_ok", "status")} == {
        "prompt_eval_count": 123, "eval_count": 45, "done_reason": "stop", "thinking_len": 50,
        "content_len": len('{"translation": "kid chakhipkhe ngahki", "notes": ""}'), "prompt_eval_duration": 1_000_000,
        "total_duration": 9_000_000, "parse_ok": True, "status": "OK"}
    assert llm.last_usage == {"input_tokens": 123, "output_tokens": 45}


def test_unparseable_content_is_flagged_not_hidden():
    llm = client(FakePost(ok_response(content="not json")))
    assert llm.generate(MESSAGES) == "not json"
    assert llm.calls[-1]["parse_ok"] is False


def test_guard_refuses_to_send_a_prompt_that_would_overflow_the_context():
    post = FakePost()
    llm = client(post, options={**RUN_CONFIG["options"], "num_ctx": 4200})  # 4096 reserved for the answer
    big = [SystemMessage("word " * 500), HumanMessage("x")]
    with pytest.raises(ContextOverflowError, match="CONTEXT_OVERFLOW"):
        llm.generate(big)
    assert post.calls == []  # never sent: Ollama would truncate silently
    assert llm.calls[-1]["status"] == "CONTEXT_OVERFLOW" and llm.calls[-1]["prompt_tokens"] > 104


def test_empty_content_after_hitting_the_length_limit_is_reasoning_exhausted():
    llm = client(FakePost(ok_response(content="", done_reason="length", thinking="x" * 9000)))
    with pytest.raises(ReasoningExhaustedError, match="REASONING_EXHAUSTED"):
        llm.generate(MESSAGES)
    assert llm.calls[-1]["status"] == "REASONING_EXHAUSTED" and llm.calls[-1]["thinking_len"] == 9000


def test_count_prompt_tokens_uses_o200k_base():
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")
    assert count_prompt_tokens(MESSAGES) >= len(enc.encode("You translate.")) + len(enc.encode("English: I eat bread."))
