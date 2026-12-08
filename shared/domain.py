"""The coach's domain logic: six tools as plain Python functions.

Nothing here knows about Claude, the API or the SDK. Each function takes the
Store plus keyword arguments and returns a SMALL dict (token optimization:
the model only ever sees the few fields it needs). Bad input raises
ToolError; each harness turns that into an `is_error` tool result.

Tools:
  update_profile  - memory: goals, eating cutoff, city, diet (replaces old values)
  log_activity    - save a gym / run / walk session
  log_meal        - save a meal, flag it if it's after the eating cutoff
  get_summary     - compact progress for today or this week vs. the goals
  lookup_food     - nutrition from the local food database (file tool)
  get_weather     - live weather from Open-Meteo (external API)
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from shared.clock import now
from shared.store import Store

FOODS_FILE = Path(__file__).resolve().parent / "data" / "foods.json"
ACTIVITY_KINDS = ("gym", "run", "walk")
GOAL_FIELDS = {"gym_per_week": "gym", "runs_per_week": "run", "walks_per_week": "walk"}
PROFILE_FIELDS = ("eating_cutoff", "city", "diet_preferences", *GOAL_FIELDS)


class ToolError(Exception):
    """Bad input or a failed lookup. The model sees the message and can retry."""


# ---------------------------------------------------------------- helpers

def _parse_date(value: str | None) -> date:
    if not value:
        return now().date()
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ToolError(f"date must be YYYY-MM-DD, got {value!r}")


def _parse_time(value: str | None) -> str:
    if not value:
        return now().strftime("%H:%M")
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
        raise ToolError(f"time must be HH:MM (24h), got {value!r}")
    return value


def _week_start(d: date) -> date:
    # The week starts on Sunday (Israeli week).
    return d - timedelta(days=(d.weekday() + 1) % 7)


def load_profile(store: Store) -> dict[str, Any]:
    return store.read("profile.json", {})


# ---------------------------------------------------------------- memory

def update_profile(store: Store, **changes: Any) -> dict[str, Any]:
    """Save long-term facts. A new value REPLACES the old one (no duplicates),
    and the old value is kept in `changes` so we can see what was overridden."""
    changes = {k: v for k, v in changes.items() if v is not None}
    unknown = set(changes) - set(PROFILE_FIELDS)
    if unknown:
        raise ToolError(f"unknown profile fields: {sorted(unknown)}")
    if not changes:
        raise ToolError("nothing to update: pass at least one field")
    if "eating_cutoff" in changes:
        changes["eating_cutoff"] = _parse_time(changes["eating_cutoff"])
    for field in GOAL_FIELDS:
        if field in changes:
            n = changes[field]
            if not isinstance(n, int) or not 0 <= n <= 14:
                raise ToolError(f"{field} must be a whole number 0-14")

    profile = load_profile(store)
    log = profile.setdefault("changes", [])
    replaced = {}
    for key, value in changes.items():
        old = profile.get(key)
        if old != value:
            if old is not None:
                replaced[key] = old
            log.append({"field": key, "old": old, "new": value, "at": now().isoformat()})
            profile[key] = value
    store.write("profile.json", profile)
    return {"saved": changes, "replaced": replaced}


# ---------------------------------------------------------------- logging

def log_activity(store: Store, kind: str, duration_min: int, distance_km: float | None = None,
                 details: str | None = None, date: str | None = None) -> dict[str, Any]:
    if kind not in ACTIVITY_KINDS:
        raise ToolError(f"kind must be one of {ACTIVITY_KINDS}, got {kind!r}")
    if not isinstance(duration_min, int) or not 1 <= duration_min <= 600:
        raise ToolError("duration_min must be a whole number 1-600")
    if distance_km is not None and not 0 < distance_km <= 100:
        raise ToolError("distance_km must be between 0 and 100")
    entry = {"date": _parse_date(date).isoformat(), "kind": kind, "duration_min": duration_min}
    if distance_km is not None:
        entry["distance_km"] = round(float(distance_km), 2)
    if details:
        entry["details"] = details[:200]
    activities = store.read("activities.json", [])
    activities.append(entry)
    store.write("activities.json", activities)
    return {"logged": entry, "total_activities": len(activities)}


def log_meal(store: Store, food: str, time: str | None = None, date: str | None = None,
             kcal: int | None = None) -> dict[str, Any]:
    food = (food or "").strip()
    if not food:
        raise ToolError("food is required")
    entry: dict[str, Any] = {"date": _parse_date(date).isoformat(), "time": _parse_time(time),
                             "food": food[:100]}
    match = _find_foods(food, limit=1)
    if kcal is not None:
        entry["kcal"] = int(kcal)
    elif match:
        entry["kcal"] = match[0]["kcal"]
    if match:
        entry["grade"] = match[0]["grade"]

    cutoff = load_profile(store).get("eating_cutoff")
    entry["after_cutoff"] = bool(cutoff and entry["time"] > cutoff)
    meals = store.read("meals.json", [])
    meals.append(entry)
    store.write("meals.json", meals)

    result: dict[str, Any] = {"logged": entry}
    if entry["after_cutoff"]:
        result["warning"] = f"eaten at {entry['time']}, after the {cutoff} cutoff"
    return result


# ---------------------------------------------------------------- reading

def get_summary(store: Store, period: str = "week", date: str | None = None) -> dict[str, Any]:
    """Counts instead of raw rows: a few dozen tokens however long the history is."""
    if period not in ("today", "week"):
        raise ToolError("period must be 'today' or 'week'")
    day = _parse_date(date)
    start = day if period == "today" else _week_start(day)
    in_range = lambda e: start.isoformat() <= e["date"] <= day.isoformat()

    acts = [a for a in store.read("activities.json", []) if in_range(a)]
    meals = [m for m in store.read("meals.json", []) if in_range(m)]
    profile = load_profile(store)

    done = {k: sum(1 for a in acts if a["kind"] == k) for k in ACTIVITY_KINDS}
    summary: dict[str, Any] = {"period": f"{start.isoformat()}..{day.isoformat()}"}
    for field, kind in GOAL_FIELDS.items():
        goal = profile.get(field)
        summary[kind] = f"{done[kind]}/{goal}" if (goal is not None and period == "week") else done[kind]
    summary["run_km"] = round(sum(a.get("distance_km", 0) for a in acts if a["kind"] == "run"), 1)
    summary["meals"] = len(meals)
    summary["late_meals"] = sum(1 for m in meals if m.get("after_cutoff"))
    summary["kcal_logged"] = sum(m.get("kcal", 0) for m in meals)
    return summary


def get_history(store: Store, kind: str = "activities", days: int = 14,
                date: str | None = None) -> dict[str, Any]:
    """Older rows, fetched only when the model asks (they are NOT in the context by default)."""
    if kind not in ("activities", "meals"):
        raise ToolError("kind must be 'activities' or 'meals'")
    if not isinstance(days, int) or not 1 <= days <= 60:
        raise ToolError("days must be a whole number 1-60")
    end = _parse_date(date)
    start = (end - timedelta(days=days - 1)).isoformat()
    rows = [r for r in store.read(f"{kind}.json", []) if start <= r["date"] <= end.isoformat()]
    return {"kind": kind, "from": start, "count": len(rows), "rows": rows[-20:]}


# ---------------------------------------------------------------- food (file tool)

def _find_foods(query: str, limit: int = 3) -> list[dict[str, Any]]:
    foods = json.loads(FOODS_FILE.read_text(encoding="utf-8"))
    q = query.lower().strip()
    words = set(re.findall(r"[a-z]+", q))

    def score(f: dict) -> int:
        name = f["name"]
        if name == q:
            return 100
        if name in q or q in name:
            return 50
        return 10 * len(words & set(name.split()))

    ranked = sorted((f for f in foods if score(f) > 0), key=score, reverse=True)
    return ranked[:limit]


def lookup_food(store: Store, query: str) -> dict[str, Any]:
    if not query or not query.strip():
        raise ToolError("query is required")
    matches = _find_foods(query)
    if not matches:
        raise ToolError(f"no food matching {query!r} in the database")
    keep = ("name", "serving", "kcal", "protein_g", "sugar_g", "grade")
    return {"matches": [{k: f[k] for k in keep} for f in matches],
            "grade_scale": "A=best .. E=worst"}


# ---------------------------------------------------------------- weather (external API)

def _http_get_json(url: str, timeout: float = 15.0) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": "healthy-routine-coach/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


# Tests replace this with a fake, so they never touch the network.
http_get_json: Callable[[str], Any] = _http_get_json


def get_weather(store: Store, city: str | None = None) -> dict[str, Any]:
    city = city or load_profile(store).get("city")
    if not city:
        raise ToolError("no city given and none saved in the profile")
    try:
        geo = http_get_json("https://geocoding-api.open-meteo.com/v1/search?"
                            + urllib.parse.urlencode({"name": city, "count": 1}))
        if not geo.get("results"):
            raise ToolError(f"city {city!r} not found")
        place = geo["results"][0]
        wx = http_get_json("https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
            "latitude": place["latitude"], "longitude": place["longitude"],
            "current": "temperature_2m,precipitation,wind_speed_10m",
            "daily": "temperature_2m_max,precipitation_probability_max",
            "timezone": "auto", "forecast_days": 1,
        }))
    except ToolError:
        raise
    except Exception as e:  # network down, blocked, bad JSON...
        raise ToolError(f"weather service unavailable: {type(e).__name__}")

    cur, daily = wx["current"], wx["daily"]
    temp, rain, wind = cur["temperature_2m"], cur["precipitation"], cur["wind_speed_10m"]
    rain_chance = daily["precipitation_probability_max"][0]
    outdoor_ok = rain < 0.5 and (rain_chance or 0) < 60 and wind < 35 and 5 <= temp <= 32
    # Compact: ~7 fields out of a response with dozens.
    return {"city": place["name"], "temp_c": temp, "max_c": daily["temperature_2m_max"][0],
            "rain_mm": rain, "rain_chance_pct": rain_chance, "wind_kmh": wind,
            "advice": "good for outdoor run/walk" if outdoor_ok else "better to train indoors (gym)"}


# ---------------------------------------------------------------- registry

TOOL_FUNCTIONS: dict[str, Callable[..., dict[str, Any]]] = {
    "update_profile": update_profile,
    "log_activity": log_activity,
    "log_meal": log_meal,
    "get_summary": get_summary,
    "get_history": get_history,
    "lookup_food": lookup_food,
    "get_weather": get_weather,
}
