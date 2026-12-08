"""tools.py - tool schemas, dispatch, and errors returned to the model.

When the model answers with stop_reason == "tool_use", its message contains
one or more `tool_use` blocks: {id, name, input}. For EACH one we must send
back a `tool_result` with the same id. All results go back together in ONE
user message (splitting them teaches the model to stop calling tools in
parallel).

If a tool fails we do not crash: we return the error text with
`is_error: true`, so the model can read it and try again or explain it.

Token optimization: results are compact JSON (no spaces) and capped in length.
"""

from __future__ import annotations

import json
from typing import Any

from API.harness import get_logger
from shared import domain
from shared.store import Store

log = get_logger(__file__)

MAX_RESULT_CHARS = 2000


def _compact(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + "...(truncated)"
    return text


def dispatch(name: str, tool_input: dict[str, Any], store: Store) -> tuple[str, bool]:
    """Run one tool. Returns (content, is_error)."""
    func = domain.TOOL_FUNCTIONS.get(name)
    if func is None:
        log(f"unknown tool {name!r} -> is_error")
        return f"Error: unknown tool {name!r}", True
    try:
        result = func(store, **tool_input)
    except domain.ToolError as e:
        log(f"{name} -> is_error: {e}")
        return f"Error: {e}", True
    except TypeError as e:            # wrong or missing arguments
        log(f"{name} bad arguments -> is_error: {e}")
        return f"Error: bad arguments for {name}: {e}", True
    except Exception as e:            # a bug in our tool: report it, keep the loop alive
        log(f"{name} crashed -> is_error: {type(e).__name__}: {e}")
        return f"Error: {name} failed ({type(e).__name__})", True
    content = _compact(result)
    log(f"{name}({_compact(tool_input)}) -> {len(content)} chars")
    return content, False


def run_tool_uses(blocks: list[Any], store: Store) -> tuple[dict[str, Any], list[str]]:
    """Run every tool_use block of one assistant message.
    Returns the single user message holding all tool_results, and the tool names."""
    results, names = [], []
    for block in blocks:
        content, is_error = dispatch(block.name, dict(block.input or {}), store)
        result = {"type": "tool_result", "tool_use_id": block.id, "content": content}
        if is_error:
            result["is_error"] = True
        results.append(result)
        names.append(block.name)
    log(f"returning {len(results)} tool_result(s) in one message")
    return {"role": "user", "content": results}, names
