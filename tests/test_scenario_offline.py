"""The whole scenario through the API harness with a scripted fake model.

This checks the plumbing end to end without a key: fresh agent per session,
clock per turn, tools really writing state, the checks, and the results file.
"""

import json
from pathlib import Path

from API.agent import CoachAgent
from shared import domain, runner
from tests.fakes import FakeClient, response, text, tool_use

ROOT = Path(__file__).resolve().parent.parent


def scripted_model():
    return [
        # session 1
        response(tool_use("update_profile", eating_cutoff="20:00", city="Jerusalem",
                          gym_per_week=3, runs_per_week=2, walks_per_week=7)),
        response(text("Saved your goals.")),
        response(tool_use("log_activity", kind="gym", duration_min=50, date="2026-11-30"),
                 tool_use("log_activity", kind="run", duration_min=28, distance_km=5, date="2026-11-29")),
        response(text("Logged both.")),
        response(tool_use("lookup_food", query="granola bar"), tool_use("lookup_food", query="protein bar")),
        response(tool_use("log_meal", food="protein bar")),
        response(text("Protein bar is better.")),
        response(tool_use("get_weather")),
        response(text("Good weather for a walk.")),
        # session 2
        response(tool_use("get_summary", period="week")),
        response(text("You did 1 of 3 gym sessions.")),
        response(tool_use("log_meal", food="pizza")),
        response(text("Logged, but it's after your 20:00 cutoff.")),
        response(tool_use("update_profile", eating_cutoff="21:00")),
        response(text("Cutoff is now 21:00.")),
    ]


def test_full_scenario_offline(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "PROJECT_ROOT", tmp_path)   # data/ goes to a temp folder
    monkeypatch.setattr(runner, "loc_report", lambda: {})
    monkeypatch.setattr(domain, "http_get_json", lambda url: (
        {"results": [{"name": "Jerusalem", "latitude": 31.7, "longitude": 35.2}]} if "geocoding" in url else
        {"current": {"temperature_2m": 12, "precipitation": 0, "wind_speed_10m": 4},
         "daily": {"temperature_2m_max": [16], "precipitation_probability_max": [10]}}))
    client = FakeClient(scripted_model())
    sessions = []

    def make_agent(store, session):
        sessions.append(session)
        return CoachAgent(client, store)       # new instance, new conversation

    out = tmp_path / "api.json"
    results = runner.run_scenario("api", str(ROOT / "scenario.json"), str(out), make_agent)

    assert sessions == [1, 2]
    assert len(results["turns"]) == 7
    failed = [t for t in results["tests"] if not t["passed"]]
    assert not failed, failed
    saved = json.loads(out.read_text(encoding="utf-8"))
    for key in ("input", "cache_read", "cache_write", "output", "model_calls", "cost_usd"):
        assert key in saved["turns"][0]["usage"]
    assert {"tools_called", "duration_s"} <= set(saved["turns"][0])
