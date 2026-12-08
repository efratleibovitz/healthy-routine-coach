"""Runs scenario.json against one harness and writes the results file.

Used by both API/main.py and SDK/main.py, so both are measured the same way:
  - the data folder is deleted first (clean state);
  - each session gets a FRESH agent instance; it only knows what is on disk;
  - before each turn the clock is set to the turn's "now";
  - per turn: tokens (input, cache read, cache write, output), model calls,
    tools called, cost and duration;
  - at the end: the pass/fail checks and the lines-of-code count.
"""

from __future__ import annotations

import ast
import json
import platform
import re
import shutil
import time
from importlib import metadata
from pathlib import Path
from typing import Any, Callable

from shared.checks import run_checks
from shared.clock import set_now
from shared.config import EFFORT, MODEL, PRICE_PER_MTOK
from shared.store import PROJECT_ROOT, Store

HARNESS_FILES = ["loop.py", "tools.py", "history.py", "memory.py", "context.py",
                 "compaction.py", "caching.py", "tokens.py"]


# ---------------------------------------------------------------- lines of code

def _docstring_lines(source: str) -> set[int]:
    lines: set[int] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
                    and isinstance(body[0].value.value, str):
                lines.update(range(body[0].lineno, body[0].end_lineno + 1))
    return lines


def code_lines(path: Path) -> int:
    """Lines of real code: no blank lines, comments or docstrings."""
    source = path.read_text(encoding="utf-8")
    skip = _docstring_lines(source)
    return sum(1 for i, line in enumerate(source.splitlines(), 1)
               if i not in skip and line.strip() and not line.strip().startswith("#"))


def loc_api() -> dict[str, int]:
    harness = PROJECT_ROOT / "API" / "harness"
    return {name: code_lines(harness / name) for name in HARNESS_FILES}


def loc_sdk() -> dict[str, int]:
    """Count lines tagged '# replaces: <file>' in SDK/ (a line may replace several files)."""
    counts = {name: 0 for name in HARNESS_FILES}
    for path in sorted((PROJECT_ROOT / "SDK").glob("*.py")):
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.search(r"#\s*replaces:\s*(.+)$", line)
            if m:
                for name in re.findall(r"[a-z_]+\.py", m.group(1)):
                    counts[name] = counts.get(name, 0) + 1
    return counts


def loc_report() -> dict[str, Any]:
    return {
        "api_harness": loc_api(),
        "sdk_replacing_lines": loc_sdk(),
        "api_total_code_lines": sum(code_lines(p) for p in (PROJECT_ROOT / "API").rglob("*.py")),
        "sdk_total_code_lines": sum(code_lines(p) for p in (PROJECT_ROOT / "SDK").glob("*.py")),
        "shared_code_lines": sum(code_lines(p) for p in (PROJECT_ROOT / "shared").glob("*.py")),
    }


# ---------------------------------------------------------------- run

def _versions() -> dict[str, str]:
    out = {"python": platform.python_version()}
    for pkg in ("anthropic", "claude-agent-sdk"):
        try:
            out[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            out[pkg] = "not installed"
    return out


def run_scenario(harness: str, scenario_path: str, out_path: str,
                 make_agent: Callable[[Store, int], Any]) -> dict[str, Any]:
    scenario = json.loads(Path(scenario_path).read_text(encoding="utf-8"))
    data_dir = PROJECT_ROOT / "data" / harness
    shutil.rmtree(data_dir, ignore_errors=True)            # clean state
    store = Store(data_dir)

    turns: list[dict[str, Any]] = []
    turn_no = 0
    for s_index, session in enumerate(scenario["sessions"], 1):
        print(f"\n=== {harness.upper()} session {s_index}: fresh agent instance ===")
        agent = make_agent(store, s_index)
        try:
            for step in session["turns"]:
                turn_no += 1
                set_now(step["now"])
                print(f"\n[turn {turn_no} | {step['now']}] USER: {step['user']}")
                r = agent.ask(step["user"])
                print(f"[turn {turn_no}] COACH: {r['reply']}")
                turns.append({"session": s_index, "turn": turn_no, "now": step["now"],
                              "user": step["user"], **r})
        finally:
            close = getattr(agent, "close", None)
            if close:
                close()
    set_now(None)

    tests = run_checks(scenario["checks"], store, turns)
    keys = ("input", "cache_read", "cache_write", "output", "model_calls", "cost_usd")
    totals = {k: round(sum(t["usage"][k] for t in turns), 6) for k in keys}
    prompt = totals["input"] + totals["cache_read"] + totals["cache_write"]
    totals["cache_hit_rate"] = round(totals["cache_read"] / prompt, 3) if prompt else 0.0
    totals["duration_s"] = round(sum(t["duration_s"] for t in turns), 2)
    # Same formula for both harnesses (the SDK's own figure may include other models' calls).
    p = PRICE_PER_MTOK
    totals["cost_from_price_table"] = round(
        (totals["input"] * p["input"] + totals["cache_read"] * p["cache_read"]
         + totals["cache_write"] * p["cache_write"] + totals["output"] * p["output"]) / 1e6, 6)

    results = {
        "harness": harness,
        "scenario": Path(scenario_path).name,
        "model": MODEL, "effort": EFFORT, "versions": _versions(),
        "run_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "turns": turns,
        "totals": totals,
        "tests": tests,
        "tests_passed": f"{sum(t['passed'] for t in tests)}/{len(tests)}",
        "lines_of_code": loc_report(),
        "final_state": {name: store.read(name, None)
                        for name in ("profile.json", "activities.json", "meals.json")},
    }
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n=== {harness.upper()} done: tests {results['tests_passed']}, "
          f"cost ${totals['cost_usd']:.4f}, cache hit rate {totals['cache_hit_rate']:.0%} ===")
    for t in tests:
        print(f"  {'PASS' if t['passed'] else 'FAIL'}  {t['name']}: {t['detail'][:100]}")
    print(f"results -> {out}")
    return results
