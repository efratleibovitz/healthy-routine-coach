"""Run the coach on the Claude Agent SDK.

    python SDK/main.py --scenario scenario.json --out results/sdk.json
    python SDK/main.py            (interactive chat)

Runs on your Claude Code login (personal use). ANTHROPIC_API_KEY must NOT be
used here, or the run is billed to the key's owner, so it is removed from
this process's environment before Claude Code starts.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from SDK.agent import CoachAgentSDK  # noqa: E402
from shared.runner import run_scenario  # noqa: E402
from shared.store import Store  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Healthy-routine coach (Claude Agent SDK)")
    parser.add_argument("--scenario")
    parser.add_argument("--out", default="results/sdk.json")
    args = parser.parse_args()

    if os.environ.pop("ANTHROPIC_API_KEY", None):
        print("note: ANTHROPIC_API_KEY was set; removed it so the SDK uses your Claude Code login.")

    if args.scenario:
        run_scenario("sdk", args.scenario, args.out,
                     make_agent=lambda store, session: CoachAgentSDK(store))
        return

    agent = CoachAgentSDK(Store())
    print("Healthy-routine coach (SDK). Empty line to quit.")
    try:
        while (text := input("\nyou> ").strip()):
            r = agent.ask(text)
            print(f"coach> {r['reply']}\n   (${r['usage']['cost_usd']:.4f}, {r['usage']['model_calls']} calls)")
    finally:
        agent.close()


if __name__ == "__main__":
    main()
