"""SDK tools: the same shared functions, wrapped with @tool and served by an
in-process MCP server. Claude Code calls them as mcp__coach__<name>.

Compare with API/harness/tools.py: no dispatch table and no tool_result
messages to build. The SDK does that. We only say what a result looks like and
mark errors with is_error, which Claude Code passes on to the model.
"""

from __future__ import annotations

import json
from typing import Any

from claude_agent_sdk import create_sdk_mcp_server, tool

from shared import domain
from shared.specs import TOOL_SPECS
from shared.store import Store

SERVER_NAME = "coach"
TOOL_NAMES = [f"mcp__{SERVER_NAME}__{spec['name']}" for spec in TOOL_SPECS]


def _make_tool(spec: dict[str, Any], store: Store):
    func = domain.TOOL_FUNCTIONS[spec["name"]]

    @tool(spec["name"], spec["description"], spec["input_schema"])  # replaces: tools.py
    async def handler(args: dict[str, Any]) -> dict[str, Any]:
        try:
            result = func(store, **args)
        except (domain.ToolError, TypeError) as e:
            return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}  # replaces: tools.py
        text = json.dumps(result, ensure_ascii=False, separators=(",", ":"))[:2000]
        return {"content": [{"type": "text", "text": text}]}

    return handler


def build_server(store: Store):
    tools = [_make_tool(spec, store) for spec in TOOL_SPECS]
    return create_sdk_mcp_server(name=SERVER_NAME, version="1.0.0", tools=tools)  # replaces: tools.py
