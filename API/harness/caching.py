"""caching.py - where the cache_control points go.

Prompt caching is a PREFIX match. The request is rendered in this order:
    tools -> system -> messages
If the beginning is byte-for-byte the same as a recent request, the API reads
it from the cache at 5% of the input price instead of processing it again.

We use two cache points:
  1. On the system prompt. Tools + system never change during a session, so
     this prefix is cached once and read on every later call.
  2. Top-level `cache_control` (automatic caching): the API puts a cache point
     on the last block of the request, so the whole conversation so far is
     cached and the NEXT call (the next tool round or the next turn) only pays
     full price for the new part.

Rules that keep the cache working (and that the rest of the harness follows):
  - the system prompt is frozen: no timestamps or memory inside it
    (context.py puts those in the user message instead);
  - the tool list is always the same, in the same order;
  - the history is append-only (history.py).
"""

from __future__ import annotations

from typing import Any

from API.harness import get_logger
from shared.specs import SYSTEM_PROMPT, TOOL_SPECS

log = get_logger(__file__)

EPHEMERAL = {"type": "ephemeral"}   # default lifetime: 5 minutes


def system_blocks() -> list[dict[str, Any]]:
    return [{"type": "text", "text": SYSTEM_PROMPT, "cache_control": EPHEMERAL}]


def tool_definitions() -> list[dict[str, Any]]:
    # Same list, same order, every call: part of the cached prefix.
    return [dict(spec) for spec in TOOL_SPECS]


def request_kwargs() -> dict[str, Any]:
    log("cache points: system prompt + automatic (end of conversation)")
    return {
        "system": system_blocks(),
        "tools": tool_definitions(),
        "cache_control": EPHEMERAL,
    }


def hit_rate(cache_read: int, prompt_tokens: int) -> float:
    return round(cache_read / prompt_tokens, 3) if prompt_tokens else 0.0
