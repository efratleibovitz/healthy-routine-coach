"""The coach agent on the raw Messages API: wires the harness files together.

One user turn:
  1. compaction.py  - if the last prompt was too big, summarize first
  2. context.py     - build the new user message (memory/now/summary + text)
  3. history.py     - append it to the conversation on disk
  4. loop.py        - model <-> tools until the model is done
  5. tokens.py      - usage + cost of every call in this turn
"""

from __future__ import annotations

import time
import uuid
from typing import Any

from API.harness import EVENTS, compaction, context, loop
from API.harness.history import History
from API.harness.memory import Memory
from API.harness.tokens import TurnUsage
from shared.store import Store


class CoachAgent:
    def __init__(self, client, store: Store | None = None, session_id: str | None = None):
        self.client = client
        self.store = store or Store()
        self.session_id = session_id or uuid.uuid4().hex[:12]
        self.history = History(self.store, self.session_id)   # loads from disk if it exists
        self.memory = Memory(self.store)
        self.last_prompt_tokens = 0

    def ask(self, text: str) -> dict[str, Any]:
        started, first_event = time.perf_counter(), len(EVENTS)
        usage = TurnUsage()

        compacted = False
        if compaction.should_compact(self.last_prompt_tokens):
            compacted = compaction.compact(self.client, self.history, usage)

        user_content = context.build_user_message(text, self.history, self.memory)
        self.history.append_message("user", user_content)

        result = loop.run(self.client, self.history, self.store, usage)
        self.last_prompt_tokens = result.last_prompt_tokens

        return {
            "reply": result.text,
            "stop_reason": result.stop_reason,
            "tools_called": result.tools_called,
            "usage": usage.to_dict(),
            "compacted": compacted,
            "duration_s": round(time.perf_counter() - started, 2),
            "harness_log": [f"[{e['file']}] {e['msg']}" for e in EVENTS[first_event:]],
        }
