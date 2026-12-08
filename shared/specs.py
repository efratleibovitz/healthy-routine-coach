"""Tool descriptions + JSON input schemas, shared by both harnesses.

Keeping them in one place means the API and SDK versions describe the tools
to the model with exactly the same words, so the token comparison is fair.
Descriptions are short on purpose: tool definitions are sent on every call.
"""

from __future__ import annotations

from typing import Any

_DATE = {"type": "string", "description": "YYYY-MM-DD; omit for today"}

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "update_profile",
        "description": "Save long-term user facts (memory). A new value replaces the old one. "
                       "Use when the user states or changes a goal, eating cutoff, city or diet.",
        "input_schema": {
            "type": "object",
            "properties": {
                "eating_cutoff": {"type": "string", "description": "No eating after this time, HH:MM"},
                "city": {"type": "string"},
                "diet_preferences": {"type": "string"},
                "gym_per_week": {"type": "integer"},
                "runs_per_week": {"type": "integer"},
                "walks_per_week": {"type": "integer"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "log_activity",
        "description": "Log a workout: gym, run or walk.",
        "input_schema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["gym", "run", "walk"]},
                "duration_min": {"type": "integer"},
                "distance_km": {"type": "number"},
                "details": {"type": "string", "description": "e.g. exercises done"},
                "date": _DATE,
            },
            "required": ["kind", "duration_min"],
            "additionalProperties": False,
        },
    },
    {
        "name": "log_meal",
        "description": "Log something the user ate. Flags it if it is after the eating cutoff.",
        "input_schema": {
            "type": "object",
            "properties": {
                "food": {"type": "string"},
                "time": {"type": "string", "description": "HH:MM; omit for now"},
                "date": _DATE,
                "kcal": {"type": "integer", "description": "only if the user gave it"},
            },
            "required": ["food"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_summary",
        "description": "Compact progress vs. weekly goals: counts of gym/run/walk, km run, meals, late meals.",
        "input_schema": {
            "type": "object",
            "properties": {
                "period": {"type": "string", "enum": ["today", "week"]},
                "date": _DATE,
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_history",
        "description": "Raw past activities or meals (max 20 rows). Use only when the summary is not enough.",
        "input_schema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["activities", "meals"]},
                "days": {"type": "integer", "description": "how many days back, 1-60"},
                "date": _DATE,
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "lookup_food",
        "description": "Nutrition for a food from the local database: kcal, protein, sugar, health grade A-E.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_weather",
        "description": "Live weather (Open-Meteo) and whether it suits an outdoor run/walk. "
                       "Uses the saved city if none is given.",
        "input_schema": {
            "type": "object",
            "properties": {"city": {"type": "string"}},
            "additionalProperties": False,
        },
    },
]

SYSTEM_PROMPT = """You are a personal healthy-routine coach: gym, running, walking and healthier eating.

Rules:
- Save goals, the eating cutoff time, the user's city and diet with update_profile as soon as the user states or changes them.
- Log every workout and meal the user reports, using the tools. Use the times and dates the user gives.
- If a request conflicts with something saved (for example eating after the cutoff), still log what actually happened, but point out the conflict clearly and briefly.
- If the user changes a saved rule, update it; do not keep both versions.
- Before suggesting an outdoor run or walk, check the weather.
- Use get_summary for progress questions; use get_history only if you need individual entries.
- Be short and encouraging: 2-4 sentences. You are not a doctor; for pain or injury suggest seeing a professional."""
