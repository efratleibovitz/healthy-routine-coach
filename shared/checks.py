"""Pass/fail checks for the scenario.

Most checks look at the SAVED STATE on disk (profile.json, activities.json,
meals.json), not at the wording of the answers. The answer text differs from
run to run; the saved state either is right or it isn't.

Each check in scenario.json is {"name", "type", ...params}. The types:
  profile_equals      profile[field] == value
  profile_change      the change log has field: old -> new
  activity_exists     an activity with kind/date (and optionally distance_km)
  meal_exists         a meal whose food contains `food`, with the given fields
  meal_count          exactly `count` meals whose food contains `food`
  tool_called         `tool` was called (optionally only in `session` / `turns`)
  tool_not_called     `tool` was NOT called (optionally only in `session` / `turns`)
  reply_contains_any  the reply of turn N contains one of `words` (text check)
"""

from __future__ import annotations

from typing import Any

from shared.store import Store


def _matches(row: dict[str, Any], expected: dict[str, Any]) -> bool:
    for key, value in expected.items():
        if isinstance(value, float) or isinstance(row.get(key), float):
            if row.get(key) is None or abs(float(row[key]) - float(value)) > 0.01:
                return False
        elif row.get(key) != value:
            return False
    return True


def _food_rows(store: Store, food: str) -> list[dict[str, Any]]:
    return [m for m in store.read("meals.json", []) if food.lower() in m["food"].lower()]


def run_check(check: dict[str, Any], store: Store, turns: list[dict[str, Any]]) -> tuple[bool, str]:
    kind = check["type"]
    profile = store.read("profile.json", {})

    if kind == "profile_equals":
        actual = profile.get(check["field"])
        return actual == check["value"], f"{check['field']} = {actual!r}"

    if kind == "profile_change":
        changes = [c for c in profile.get("changes", []) if c["field"] == check["field"]]
        ok = any(c["old"] == check["old"] and c["new"] == check["new"] for c in changes)
        return ok, f"changes: {[(c['old'], c['new']) for c in changes]}"

    if kind == "activity_exists":
        expected = {k: v for k, v in check.items() if k in ("kind", "date", "distance_km")}
        rows = store.read("activities.json", [])
        ok = any(_matches(a, expected) for a in rows)
        return ok, f"{len(rows)} activities: {[(a['date'], a['kind']) for a in rows]}"

    if kind == "meal_exists":
        rows = _food_rows(store, check["food"])
        ok = any(_matches(m, check.get("with", {})) for m in rows)
        return ok, f"matching meals: {rows}"

    if kind == "meal_count":
        rows = _food_rows(store, check["food"])
        return len(rows) == check["count"], f"{len(rows)} meal(s) with {check['food']!r}"

    if kind in ("tool_called", "tool_not_called"):
        session, only = check.get("session"), check.get("turns")
        called = [t for turn in turns
                  if (session is None or turn["session"] == session)
                  and (only is None or turn["turn"] in only)
                  for t in turn["tools_called"]]
        present = check["tool"] in called
        ok = present if kind == "tool_called" else not present
        return ok, f"tools (session={session}, turns={only}): {called}"

    if kind == "reply_contains_any":
        turn = next(t for t in turns if t["turn"] == check["turn"])
        reply = turn["reply"].lower()
        ok = any(w.lower() in reply for w in check["words"])
        return ok, f"turn {check['turn']} reply: {turn['reply'][:120]!r}"

    raise ValueError(f"unknown check type {kind!r}")


def run_checks(checks: list[dict[str, Any]], store: Store, turns: list[dict[str, Any]]) -> list[dict]:
    results = []
    for check in checks:
        try:
            passed, detail = run_check(check, store, turns)
        except Exception as e:   # a broken check is a failed check, not a crash
            passed, detail = False, f"check error: {type(e).__name__}: {e}"
        results.append({"name": check["name"], "type": check["type"],
                        "passed": passed, "detail": detail})
    return results
