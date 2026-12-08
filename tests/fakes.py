"""A fake Anthropic client for offline tests: no network, no API key.

You give it a script: the responses the "model" should return, in order.
It returns real `anthropic.types.Message` objects (so the harness code
runs exactly as in production) and records every request it received,
so tests can check what the harness sent.
"""

from __future__ import annotations

import copy
import itertools
from typing import Any

from anthropic.types import Message

from shared.config import MODEL

_ids = itertools.count(1)


def text(t: str) -> dict:
    return {"type": "text", "text": t}


def thinking(sig: str = "sig") -> dict:
    # Opus 5.5 returns thinking blocks with empty text by default.
    return {"type": "thinking", "thinking": "", "signature": sig}


def tool_use(name: str, **tool_input: Any) -> dict:
    return {"type": "tool_use", "id": f"toolu_{next(_ids):04d}", "name": name, "input": tool_input}


def response(*blocks: dict, stop_reason: str | None = None, input_tokens: int = 100,
             cache_read: int = 0, cache_write: int = 0, output_tokens: int = 20) -> Message:
    if stop_reason is None:
        stop_reason = "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end_turn"
    return Message.model_validate({
        "id": f"msg_{next(_ids):04d}", "type": "message", "role": "assistant", "model": MODEL,
        "content": list(blocks), "stop_reason": stop_reason, "stop_sequence": None,
        "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens,
                  "cache_read_input_tokens": cache_read, "cache_creation_input_tokens": cache_write},
    })


class _Messages:
    def __init__(self, owner: "FakeClient"):
        self.owner = owner

    def create(self, **kwargs: Any) -> Message:
        self.owner.requests.append(copy.deepcopy(kwargs))
        if not self.owner.script:
            raise AssertionError("FakeClient: the model was called more times than scripted")
        return self.owner.script.pop(0)


class FakeClient:
    def __init__(self, script: list[Message]):
        self.script = list(script)
        self.requests: list[dict[str, Any]] = []
        self.messages = _Messages(self)
