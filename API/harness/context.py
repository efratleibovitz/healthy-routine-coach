"""context.py - what goes into each turn.

Context engineering = the model gets only what is relevant, not everything.

Each new user message is built from up to four blocks:
  1. <conversation_summary>  only right after a compaction (the old turns are gone)
  2. <memory>                the saved profile, only when this conversation
                             does not have it yet (first turn, or after compaction).
                             Later turns already have it in the history.
  3. <now>                   date and time, every turn (one short line), so
                             "I ate pizza now" gets the right time
  4. the user's own text

What is deliberately NOT sent:
  - the full activity / meal logs: the model calls get_summary or get_history
    when it needs them, and gets a compact answer;
  - the memory change log (profile.json "changes");
  - the memory again on every turn.

Why here and not in the system prompt? The system prompt must stay frozen
(caching.py and Opus 5.5's thinking signatures). Adding blocks to the NEW user
message only appends to the conversation, so nothing earlier changes.
"""

from __future__ import annotations

from typing import Any

from API.harness import get_logger
from API.harness.history import History
from API.harness.memory import Memory
from shared.clock import now

log = get_logger(__file__)

MEMORY_TAG = "<memory>"


def _has_memory_block(messages: list[dict[str, Any]]) -> bool:
    for message in messages:
        if message["role"] != "user" or not isinstance(message["content"], list):
            continue
        for block in message["content"]:
            if block.get("type") == "text" and block["text"].startswith(MEMORY_TAG):
                return True
    return False


def build_user_message(text: str, history: History, memory: Memory) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    sent = history.messages()
    included = []

    summary = history.last_summary()
    if summary and not sent:
        blocks.append({"type": "text",
                       "text": f"<conversation_summary>\n{summary}\n</conversation_summary>"})
        included.append("summary")

    if not _has_memory_block(sent):
        blocks.append({"type": "text", "text": f"{MEMORY_TAG}\n{memory.render()}\n</memory>"})
        included.append("memory")

    blocks.append({"type": "text", "text": f"<now>{now():%A %Y-%m-%d %H:%M}</now>"})
    blocks.append({"type": "text", "text": text})
    included += ["now", "user text"]
    log(f"turn context = {' + '.join(included)} (logs available via tools only)")
    return blocks
