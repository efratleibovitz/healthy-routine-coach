"""Run scenario.json through the API harness with a SCRIPTED FAKE model (no key, no cost).

    python run_offline.py      -> results/api-offline.json

What this shows: the API harness works end to end (fresh agent per session,
clock per turn, tools really writing state, all 12 checks on the saved state).
What it does NOT show: how the real model behaves, or real token counts.
The model's answers come from the script in tests/test_scenario_offline.py,
and the weather API is stubbed. So the token and cost fields are removed from
the output: the fake's numbers are placeholders, not measurements.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from API.agent import CoachAgent  # noqa: E402
from shared import domain, runner  # noqa: E402
from tests.fakes import FakeClient  # noqa: E402
from tests.test_scenario_offline import scripted_model  # noqa: E402

OUT = ROOT / "results" / "api-offline.json"
NOTE = ("OFFLINE RUN: scripted fake model (tests/test_scenario_offline.py), weather API stubbed. "
        "Proves the API harness and the checks work end to end. Token and cost fields are omitted "
        "because the fake does not produce real usage. This is NOT a run against claude-opus-5-5.")


def fake_weather(url: str):
    if "geocoding" in url:
        return {"results": [{"name": "Jerusalem", "latitude": 31.7, "longitude": 35.2}]}
    return {"current": {"temperature_2m": 12, "precipitation": 0, "wind_speed_10m": 4},
            "daily": {"temperature_2m_max": [16], "precipitation_probability_max": [10]}}


def main() -> None:
    domain.http_get_json = fake_weather
    client = FakeClient(scripted_model())
    results = runner.run_scenario("api", str(ROOT / "scenario.json"), str(OUT),
                                  make_agent=lambda store, session: CoachAgent(client, store))

    # Keep only what the offline run really measured.
    for turn in results["turns"]:
        turn["usage"] = {"model_calls": turn["usage"]["model_calls"]}
    results["totals"] = {"model_calls": sum(t["usage"]["model_calls"] for t in results["turns"])}
    results = {"mode": NOTE, **results, "model": "scripted fake (offline)"}
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n{NOTE}\nchecks passed: {results['tests_passed']} -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
