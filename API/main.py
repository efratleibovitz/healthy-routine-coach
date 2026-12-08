"""Run the coach on the raw Messages API.

    python API/main.py --scenario scenario.json --out results/api.json
    python API/main.py            (interactive chat)

Needs a Claude Console API key, set ONLY in the terminal (never in code/Git):
    PowerShell:  $env:ANTHROPIC_API_KEY = "sk-ant-..."
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import anthropic  # noqa: E402

from API.agent import CoachAgent  # noqa: E402
from shared.runner import run_scenario  # noqa: E402
from shared.store import Store  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Healthy-routine coach (raw Messages API)")
    parser.add_argument("--scenario")
    parser.add_argument("--out", default="results/api.json")
    args = parser.parse_args()

    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set. In PowerShell: $env:ANTHROPIC_API_KEY = \"sk-ant-...\"")
    client = anthropic.Anthropic()

    if args.scenario:
        run_scenario("api", args.scenario, args.out,
                     make_agent=lambda store, session: CoachAgent(client, store))
        return

    agent = CoachAgent(client, Store())
    print("Healthy-routine coach (API). Empty line to quit.")
    while (text := input("\nyou> ").strip()):
        r = agent.ask(text)
        print(f"coach> {r['reply']}\n   (${r['usage']['cost_usd']:.4f}, {r['usage']['model_calls']} calls)")


if __name__ == "__main__":
    main()
