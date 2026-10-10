"""Keep only the final answer from reasoning-model output.

LM Studio normally returns gpt-oss reasoning in a separate `reasoning` field (verified in preflight P6),
so `content` is already clean. These rules cover servers or models that inline it instead.
"""

import re

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)
_HARMONY_FINAL = "<|channel|>final<|message|>"
_CONTROL_TOKENS = ("<|return|>", "<|end|>", "<|im_end|>")


def extract_final_answer(text: str | None) -> str:
    if not text:
        return ""
    if _HARMONY_FINAL in text:
        text = text.rsplit(_HARMONY_FINAL, 1)[1]
    text = _THINK.sub("", text)
    for token in _CONTROL_TOKENS:
        text = text.replace(token, "")
    return text.strip()
