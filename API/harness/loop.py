"""loop.py - the agent loop.

    call the model
    while stop_reason == "tool_use":
        run every requested tool (tools.py)
        send ALL tool_results back in ONE user message
        call the model again
    -> the final text is the answer for this turn

Each assistant message is appended to the history exactly as returned
(thinking blocks included), and so is each tool_result message.
MAX_ROUNDS stops a model that keeps calling tools forever.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from API.harness import caching, get_logger, tools
from API.harness.history import History
from API.harness.tokens import TurnUsage, last_prompt_size
from shared.config import EFFORT, MAX_TOKENS, MODEL
from shared.store import Store

log = get_logger(__file__)

MAX_ROUNDS = 12


@dataclass
class LoopResult:
    text: str
    stop_reason: str
    tools_called: list[str] = field(default_factory=list)
    last_prompt_tokens: int = 0


def run(client, history: History, store: Store, usage: TurnUsage) -> LoopResult:
    tools_called: list[str] = []
    for round_no in range(1, MAX_ROUNDS + 1):
        response = client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            output_config={"effort": EFFORT},   # thinking is adaptive by default on Opus 5.5
            messages=history.messages(),
            **caching.request_kwargs(),
        )
        usage.add(response.usage, purpose=f"round {round_no}")
        log(f"model call #{round_no} -> stop_reason={response.stop_reason}")
        history.append_message("assistant", response.content)

        if response.stop_reason == "tool_use":
            tool_uses = [b for b in response.content if b.type == "tool_use"]
            result_message, names = tools.run_tool_uses(tool_uses, store)
            history.append_message("user", result_message["content"])
            tools_called += names
            continue
        if response.stop_reason == "pause_turn":   # server asked us to just continue
            continue

        text = "".join(b.text for b in response.content if b.type == "text").strip()
        if response.stop_reason == "refusal":
            text = text or "(the model declined this request)"
        return LoopResult(text, response.stop_reason, tools_called, last_prompt_size(response.usage))

    log(f"stopped after {MAX_ROUNDS} rounds")
    return LoopResult("(stopped: too many tool rounds)", "max_rounds", tools_called,
                      last_prompt_size(response.usage))
