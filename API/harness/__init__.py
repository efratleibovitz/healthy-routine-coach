"""The hand-written harness. Each responsibility lives in its own file.

Every runtime action is logged with the name of the file that did it, e.g.
    [loop.py] model call #2 -> stop_reason=tool_use
The log lines are also collected in EVENTS so main.py can save them per turn.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable

EVENTS: list[dict[str, Any]] = []
VERBOSE = True


def get_logger(file: str) -> Callable[..., None]:
    name = Path(file).name

    def log(message: str, **data: Any) -> None:
        EVENTS.append({"file": name, "msg": message, **data})
        if VERBOSE:
            print(f"  [{name}] {message}", file=sys.stderr, flush=True)

    return log
