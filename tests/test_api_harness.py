"""Offline tests of the API harness, using the fake client (no key, no network)."""

import json

from API.agent import CoachAgent
from API.harness import EVENTS, compaction
from API.harness.history import History
from API.harness.tokens import TurnUsage
from tests.fakes import FakeClient, response, text, thinking, tool_use


def test_loop_runs_tools_until_end_turn(store):
    client = FakeClient([
        response(thinking(), tool_use("log_activity", kind="gym", duration_min=50)),
        response(thinking(), text("Logged!")),
    ])
    r = CoachAgent(client, store).ask("I did 50 min of gym")
    assert r["reply"] == "Logged!"
    assert r["tools_called"] == ["log_activity"]
    assert r["usage"]["model_calls"] == 2
    assert store.read("activities.json", [])[0]["kind"] == "gym"


def test_all_tool_results_go_back_in_one_message_and_errors_are_is_error(store):
    client = FakeClient([
        response(tool_use("log_activity", kind="swim", duration_min=30),
                 tool_use("lookup_food", query="apple"),
                 tool_use("no_such_tool")),
        response(text("ok")),
    ])
    CoachAgent(client, store).ask("x")
    last = client.requests[1]["messages"][-1]
    assert last["role"] == "user" and len(last["content"]) == 3
    errors = [b.get("is_error", False) for b in last["content"]]
    assert errors == [True, False, True]
    assert "swim" in last["content"][0]["content"]


def test_history_is_append_only_and_thinking_blocks_are_sent_back_unchanged(store):
    client = FakeClient([
        response(thinking("sig-1"), tool_use("lookup_food", query="pizza")),
        response(thinking("sig-2"), text("first")),
        response(thinking("sig-3"), text("second")),
    ])
    agent = CoachAgent(client, store, session_id="s")
    agent.ask("one")
    agent.ask("two")
    sent = [req["messages"] for req in client.requests]
    for earlier, later in zip(sent, sent[1:]):
        assert later[:len(earlier)] == earlier          # every request extends the previous one
    assert sent[1][1]["content"][0] == {"type": "thinking", "thinking": "", "signature": "sig-1"}


def test_fresh_instance_loads_history_from_disk(store):
    client = FakeClient([response(text("hi")), response(text("again"))])
    CoachAgent(client, store, session_id="s1").ask("hello")
    again = CoachAgent(client, store, session_id="s1")
    assert len(again.history.messages()) == 2
    again.ask("still there?")
    assert client.requests[1]["messages"][0]["content"][-1]["text"] == "hello"


def test_cache_points_and_frozen_prefix(store):
    client = FakeClient([response(tool_use("get_summary")), response(text("ok"))])
    CoachAgent(client, store).ask("progress?")
    a, b = client.requests
    assert a["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert a["cache_control"] == {"type": "ephemeral"}       # automatic cache point
    assert a["system"] == b["system"] and a["tools"] == b["tools"]


def test_context_sends_memory_once_and_now_every_turn(store):
    store.write("profile.json", {"eating_cutoff": "20:00", "changes": [{"field": "x"}]})
    client = FakeClient([response(text("a")), response(text("b"))])
    agent = CoachAgent(client, store)
    agent.ask("first")
    agent.ask("second")
    first_user, second_user = (m for m in client.requests[1]["messages"] if m["role"] == "user")
    first_texts = [b["text"] for b in first_user["content"]]
    second_texts = [b["text"] for b in second_user["content"]]
    assert any(t.startswith("<memory>") and "20:00" in t for t in first_texts)
    assert not any(t.startswith("<memory>") for t in second_texts)
    assert any(t.startswith("<now>Monday 2026-11-30 13:00") for t in second_texts)
    assert "changes" not in json.dumps(first_texts)          # change log is not sent


def test_compaction_replaces_history_with_one_summary(store, monkeypatch):
    monkeypatch.setattr(compaction, "THRESHOLD", 1000)
    client = FakeClient([
        response(text("answer 1"), input_tokens=1500),               # big prompt -> compact next turn
        response(text("<summary>User cutoff 20:00, ran 5 km.</summary>")),
        response(text("answer 2")),
    ])
    agent = CoachAgent(client, store, session_id="c")
    agent.ask("turn one")
    r = agent.ask("turn two")
    assert r["compacted"] is True
    after = client.requests[2]["messages"]
    assert len(after) == 1                                          # summary + memory + now + text, one message
    blocks = [b["text"] for b in after[0]["content"]]
    assert "ran 5 km" in blocks[0] and blocks[-1] == "turn two"
    assert any(b.startswith("<memory>") for b in blocks)
    lines = History(store, "c").path.read_text(encoding="utf-8").splitlines()
    assert any('"kind": "compaction"' in line for line in lines)    # old lines kept on disk
    assert r["usage"]["model_calls"] == 2                           # summary call is counted


def test_token_cost_math():
    usage = TurnUsage()
    usage.add(response(text("x"), input_tokens=1_000_000, cache_read=1_000_000,
                       cache_write=1_000_000, output_tokens=1_000_000).usage)
    assert round(usage.cost_usd(), 2) == 4.00 + 0.20 + 5.00 + 20.00


def test_every_action_is_logged_with_its_file(store):
    CoachAgent(FakeClient([response(text("ok"))]), store).ask("hi")
    files = {e["file"] for e in EVENTS}
    assert {"loop.py", "history.py", "context.py", "memory.py", "caching.py", "tokens.py"} <= files
