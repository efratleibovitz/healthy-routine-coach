"""Offline tests of the SDK version's configuration (Claude Code is not started)."""

import asyncio
import re
from pathlib import Path

from SDK.agent import build_options, write_memory_file
from SDK.tools import TOOL_NAMES, build_server
from shared import domain
from shared.runner import HARNESS_FILES
from shared.specs import SYSTEM_PROMPT

SDK_DIR = Path(__file__).resolve().parent.parent / "SDK"


def test_options_custom_prompt_restricted_tools_strict_mcp(store):
    o = build_options(store)
    assert o.system_prompt == SYSTEM_PROMPT
    assert o.tools == []                                   # no built-in Claude Code tools
    assert o.allowed_tools == TOOL_NAMES and len(TOOL_NAMES) == 7
    assert o.strict_mcp_config is True
    assert o.setting_sources == ["project"]
    assert o.model == "claude-opus-5-5" and o.effort == "medium"


def test_resume_passes_session_id(store):
    assert build_options(store, resume="abc").resume == "abc"


def test_memory_file_written_for_claude_code(store):
    domain.update_profile(store, eating_cutoff="20:00", gym_per_week=3)
    write_memory_file(store)
    text = (store.data_dir / "CLAUDE.md").read_text(encoding="utf-8")
    assert "No eating after: 20:00" in text and "gym sessions/week: 3" in text


def test_sdk_tool_returns_is_error_on_bad_input(store):
    server = build_server(store)
    assert server["type"] == "sdk" and server["name"] == "coach"
    from SDK.tools import _make_tool
    from shared.specs import TOOL_SPECS
    spec = next(s for s in TOOL_SPECS if s["name"] == "log_activity")
    handler = _make_tool(spec, store).handler
    bad = asyncio.run(handler({"kind": "swim", "duration_min": 5}))
    good = asyncio.run(handler({"kind": "run", "duration_min": 20, "distance_km": 3}))
    assert bad["is_error"] is True and "swim" in bad["content"][0]["text"]
    assert "is_error" not in good and store.read("activities.json", [])[0]["kind"] == "run"


def test_every_harness_file_has_a_replacing_line_in_sdk():
    tagged = set()
    for path in SDK_DIR.glob("*.py"):
        for m in re.finditer(r"#\s*replaces:\s*(.+)", path.read_text(encoding="utf-8")):
            tagged.update(re.findall(r"[a-z_]+\.py", m.group(1)))
    assert set(HARNESS_FILES) <= tagged
