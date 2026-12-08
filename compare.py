"""Build the API-vs-SDK tables from results/api.json and results/sdk.json and
write them into REPORT.md between the TABLES markers.

    python compare.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
START, END = "<!-- TABLES:START -->", "<!-- TABLES:END -->"
FILES = ["loop.py", "tools.py", "history.py", "memory.py", "context.py",
         "compaction.py", "caching.py", "tokens.py"]


def load(name: str) -> dict | None:
    path = ROOT / "results" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def cell(r: dict | None, fn, fmt="{}") -> str:
    if r is None:
        return "_not run yet_"
    return fmt.format(fn(r))


def build(api: dict | None, sdk: dict | None) -> str:
    T = lambda r: r["totals"]
    rows = [
        ("Input tokens (uncached)", lambda r: T(r)["input"], "{:,}"),
        ("Cache read tokens", lambda r: T(r)["cache_read"], "{:,}"),
        ("Cache write tokens", lambda r: T(r)["cache_write"], "{:,}"),
        ("Output tokens", lambda r: T(r)["output"], "{:,}"),
        ("Prompt tokens in total", lambda r: T(r)["input"] + T(r)["cache_read"] + T(r)["cache_write"], "{:,}"),
        ("Cache hit rate", lambda r: T(r)["cache_hit_rate"], "{:.1%}"),
        ("Model calls", lambda r: T(r)["model_calls"], "{}"),
        ("Cost reported by the harness", lambda r: T(r)["cost_usd"], "${:.4f}"),
        ("Cost from the Opus 5.5 price table", lambda r: T(r)["cost_from_price_table"], "${:.4f}"),
        ("Duration (7 turns)", lambda r: T(r)["duration_s"], "{:.1f} s"),
        ("Tests passed", lambda r: r["tests_passed"], "{}"),
    ]
    out = ["### Totals (scenario: 7 turns, 2 sessions)", "",
           "| Metric | API | SDK |", "|---|---:|---:|"]
    out += [f"| {label} | {cell(api, fn, fmt)} | {cell(sdk, fn, fmt)} |" for label, fn, fmt in rows]

    out += ["", "### Per turn", "",
            "| # | User | API calls | API tools | API $ | SDK calls | SDK tools | SDK $ |",
            "|---|---|---:|---|---:|---:|---|---:|"]
    n = len((sdk or api or {"turns": []})["turns"])
    for i in range(n):
        a = api["turns"][i] if api else None
        s = sdk["turns"][i] if sdk else None
        user = (s or a)["user"][:45].replace("|", "/") + "..."
        part = lambda t: (["-", "-", "-"] if t is None else
                          [str(t["usage"]["model_calls"]), ", ".join(t["tools_called"]) or "-",
                           f"{t['usage']['cost_usd']:.4f}"])
        out.append(f"| {i + 1} | {user} | " + " | ".join(part(a) + part(s)) + " |")

    loc = (sdk or api or {}).get("lines_of_code", {})
    out += ["", "### Lines of code per harness component", "",
            "API = code lines in `API/harness/<file>` (no blank lines, comments or docstrings). "
            "SDK = lines in `SDK/` tagged `# replaces: <file>`.", "",
            "| Component | API | SDK |", "|---|---:|---:|"]
    for f in FILES:
        out.append(f"| {f} | {loc.get('api_harness', {}).get(f, '?')} | "
                   f"{loc.get('sdk_replacing_lines', {}).get(f, '?')} |")
    out.append(f"| **total** | **{sum(loc.get('api_harness', {}).values())}** | "
               f"**{sum(loc.get('sdk_replacing_lines', {}).values())}** |")
    out += ["", f"Whole folders: API/ {loc.get('api_total_code_lines', '?')} code lines, "
                f"SDK/ {loc.get('sdk_total_code_lines', '?')}, shared/ (used by both) "
                f"{loc.get('shared_code_lines', '?')}."]

    out += ["", "### Tests", "", "| Test | API | SDK |", "|---|:-:|:-:|"]
    names = [t["name"] for t in (sdk or api or {"tests": []})["tests"]]
    for i, name in enumerate(names):
        mark = lambda r: "_n/a_" if r is None else ("PASS" if r["tests"][i]["passed"] else "**FAIL**")
        out.append(f"| {name} | {mark(api)} | {mark(sdk)} |")

    meta = sdk or api
    if meta:
        out += ["", f"Model `{meta['model']}`, effort `{meta['effort']}`, "
                    f"anthropic {meta['versions'].get('anthropic')}, "
                    f"claude-agent-sdk {meta['versions'].get('claude-agent-sdk')}, "
                    f"Python {meta['versions'].get('python')}. Each run starts from an empty data folder."]
    return "\n".join(out)


def main() -> None:
    api, sdk = load("api"), load("sdk")
    report = ROOT / "REPORT.md"
    text = report.read_text(encoding="utf-8")
    tables = build(api, sdk)
    text = re.sub(re.escape(START) + ".*?" + re.escape(END),
                  lambda _: f"{START}\n{tables}\n{END}", text, flags=re.S)
    report.write_text(text, encoding="utf-8")
    print(f"REPORT.md tables updated (api: {'yes' if api else 'missing'}, sdk: {'yes' if sdk else 'missing'})")


if __name__ == "__main__":
    main()
