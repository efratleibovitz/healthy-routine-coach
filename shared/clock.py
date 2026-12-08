"""The agent's idea of "now".

Normally this is the real time. The scenario sets COACH_NOW (for example
"2026-12-06T22:30") before each turn, so "I'm eating pizza now" always
happens at 22:30 and the tests give the same result every time you run them.
"""

from __future__ import annotations

import os
from datetime import datetime


def now() -> datetime:
    fixed = os.environ.get("COACH_NOW")
    if fixed:
        return datetime.fromisoformat(fixed)
    return datetime.now().replace(second=0, microsecond=0)


def set_now(value: str | None) -> None:
    if value:
        os.environ["COACH_NOW"] = value
    else:
        os.environ.pop("COACH_NOW", None)
