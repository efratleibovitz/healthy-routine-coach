"""Offline tests of the shared tools (the domain code both harnesses use)."""

import pytest

from shared import domain


def test_profile_update_replaces_and_keeps_change_log(store):
    domain.update_profile(store, eating_cutoff="20:00")
    out = domain.update_profile(store, eating_cutoff="21:00")
    profile = store.read("profile.json", {})
    assert profile["eating_cutoff"] == "21:00"
    assert out["replaced"] == {"eating_cutoff": "20:00"}
    assert [(c["old"], c["new"]) for c in profile["changes"]] == [(None, "20:00"), ("20:00", "21:00")]


def test_meal_after_cutoff_is_flagged(store):
    domain.update_profile(store, eating_cutoff="20:00")
    late = domain.log_meal(store, food="pizza", time="22:30")
    early = domain.log_meal(store, food="apple", time="12:00")
    assert late["logged"]["after_cutoff"] is True and "warning" in late
    assert early["logged"]["after_cutoff"] is False


def test_summary_counts_against_goals_and_week_starts_sunday(store):
    domain.update_profile(store, gym_per_week=3)
    domain.log_activity(store, kind="gym", duration_min=50, date="2026-11-30")   # Monday
    domain.log_activity(store, kind="run", duration_min=28, distance_km=5, date="2026-11-29")  # Sunday
    domain.log_activity(store, kind="walk", duration_min=30, date="2026-11-28")  # Saturday: last week
    s = domain.get_summary(store, period="week", date="2026-12-02")
    assert s["gym"] == "1/3" and s["run"] == 1 and s["walk"] == 0 and s["run_km"] == 5.0


@pytest.mark.parametrize("call", [
    lambda s: domain.log_activity(s, kind="swim", duration_min=10),
    lambda s: domain.log_meal(s, food="x", time="25:00"),
    lambda s: domain.update_profile(s, eating_cutoff="late"),
    lambda s: domain.lookup_food(s, query="zzzz"),
])
def test_bad_input_raises_tool_error(store, call):
    with pytest.raises(domain.ToolError):
        call(store)


def test_weather_is_compact_and_uses_saved_city(store, monkeypatch):
    calls = []

    def fake_get(url):
        calls.append(url)
        if "geocoding" in url:
            return {"results": [{"name": "Jerusalem", "latitude": 31.7, "longitude": 35.2}]}
        return {"current": {"temperature_2m": 12, "precipitation": 0, "wind_speed_10m": 4},
                "daily": {"temperature_2m_max": [16], "precipitation_probability_max": [10]},
                "lots_of": "other fields"}

    monkeypatch.setattr(domain, "http_get_json", fake_get)
    domain.update_profile(store, city="Jerusalem")
    w = domain.get_weather(store)
    assert "Jerusalem" in calls[0] and w["advice"].startswith("good")
    assert set(w) == {"city", "temp_c", "max_c", "rain_mm", "rain_chance_pct", "wind_kmh", "advice"}


def test_weather_network_failure_becomes_tool_error(store, monkeypatch):
    def broken(url):
        raise OSError("blocked")
    monkeypatch.setattr(domain, "http_get_json", broken)
    with pytest.raises(domain.ToolError, match="unavailable"):
        domain.get_weather(store, city="Jerusalem")
