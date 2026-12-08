"""The coach on the Claude Agent SDK: Claude Code is the harness, we define it.

Every line that takes over the job of an API/harness file is marked
`# replaces: <file>`. Compare this one file with the 8 files in API/harness/.

Memory: at the start of a session the saved profile is written to CLAUDE.md
in the agent's working folder, and `setting_sources=["project"]` makes Claude
Code load it into the context. Writing memory still goes through the
update_profile tool, so both versions save it the same way.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ClaudeSDKClient,
                              ResultMessage, SystemMessage, ToolUseBlock)

from SDK.tools import SERVER_NAME, TOOL_NAMES, build_server
from shared.clock import now
from shared.config import EFFORT, MODEL
from shared.domain import load_profile
from shared.specs import SYSTEM_PROMPT
from shared.store import Store

LABELS = {"eating_cutoff": "No eating after", "city": "City", "diet_preferences": "Diet",
          "gym_per_week": "Goal: gym sessions/week", "runs_per_week": "Goal: runs/week",
          "walks_per_week": "Goal: walks/week"}


def write_memory_file(store: Store) -> None:
    profile = load_profile(store)  # replaces: memory.py
    lines = [f"- {LABELS[k]}: {profile[k]}" for k in LABELS if k in profile] or ["Nothing saved yet."]  # replaces: memory.py
    (store.data_dir / "CLAUDE.md").write_text("# What I know about the user\n" + "\n".join(lines) + "\n", encoding="utf-8")  # replaces: memory.py


def build_options(store: Store, resume: str | None = None) -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        model=MODEL,
        effort=EFFORT,
        system_prompt=SYSTEM_PROMPT,                         # custom system prompt (not Claude Code's)
        tools=[],                                            # no built-in tools (no Bash/Read/Edit...)
        mcp_servers={SERVER_NAME: build_server(store)},      # replaces: tools.py
        allowed_tools=TOOL_NAMES,                            # replaces: tools.py
        strict_mcp_config=True,                              # only our MCP server
        permission_mode="dontAsk",                           # anything not allowed is denied, never prompts
        cwd=str(store.data_dir),                             # replaces: memory.py
        setting_sources=["project"],                         # replaces: memory.py
        resume=resume,                                       # replaces: history.py
        max_turns=12,                                        # replaces: loop.py
        # automatic in Claude Code:                          # replaces: compaction.py, caching.py
    )


class CoachAgentSDK:
    def __init__(self, store: Store, resume: str | None = None):
        self.store = store
        write_memory_file(store)
        self.options = build_options(store, resume)
        self.loop = asyncio.new_event_loop()
        self.client: ClaudeSDKClient | None = None
        self.session_id = resume
        self.init_info: dict[str, Any] = {}
        self._session_cost = 0.0

    async def _ask(self, text: str) -> dict[str, Any]:
        if self.client is None:
            self.client = ClaudeSDKClient(self.options)
            await self.client.connect()
        prompt = f"<now>{now():%A %Y-%m-%d %H:%M}</now>\n{text}"   # replaces: context.py
        await self.client.query(prompt)                             # replaces: loop.py
        tools_called, message_ids, log, result = [], set(), [], None
        async for msg in self.client.receive_response():           # replaces: loop.py
            if isinstance(msg, SystemMessage) and msg.subtype == "init":
                self.init_info = {"tools": msg.data.get("tools"), "model": msg.data.get("model")}
                log.append(f"[claude code] init: {len(msg.data.get('tools') or [])} tools, model={msg.data.get('model')}")
            elif isinstance(msg, AssistantMessage):
                message_ids.add(msg.message_id)
                for block in msg.content:
                    if isinstance(block, ToolUseBlock):
                        name = block.name.removeprefix(f"mcp__{SERVER_NAME}__")
                        tools_called.append(name)
                        log.append(f"[claude code] tool call: {name}")
            elif isinstance(msg, ResultMessage):
                result = msg
        self.session_id = result.session_id                         # replaces: history.py
        return {"result": result, "tools": tools_called, "calls": len(message_ids - {None}), "log": log}

    def ask(self, text: str) -> dict[str, Any]:
        started = time.perf_counter()
        out = self.loop.run_until_complete(self._ask(text))
        result: ResultMessage = out["result"]
        u = result.usage or {}                                      # replaces: tokens.py
        # total_cost_usd adds up over the whole session, so this turn's cost is the difference.
        session_cost = result.total_cost_usd or 0.0                 # replaces: tokens.py
        turn_cost, self._session_cost = session_cost - self._session_cost, session_cost  # replaces: tokens.py
        usage = {"input": u.get("input_tokens", 0),                 # replaces: tokens.py
                 "cache_read": u.get("cache_read_input_tokens", 0),  # replaces: tokens.py
                 "cache_write": u.get("cache_creation_input_tokens", 0),  # replaces: tokens.py
                 "output": u.get("output_tokens", 0),               # replaces: tokens.py
                 "model_calls": out["calls"] or result.num_turns,
                 "cost_usd": round(turn_cost, 6)}                   # replaces: tokens.py
        return {"reply": (result.result or "").strip(), "stop_reason": result.stop_reason or result.subtype,
                "tools_called": out["tools"], "usage": usage, "compacted": False,
                "duration_s": round(time.perf_counter() - started, 2),
                "session_id": self.session_id, "num_turns": result.num_turns,
                "session_cost_usd": round(session_cost, 6),
                "model_usage": result.model_usage,
                "harness_log": out["log"]}

    def close(self) -> None:
        if self.client is not None:
            self.loop.run_until_complete(self.client.disconnect())
        self.loop.close()
