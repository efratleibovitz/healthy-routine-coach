"""Where the agent's state lives on disk.

Every piece of saved state (activities, meals, the user's profile/memory)
is one JSON file inside a data directory. Both the API and the SDK version
use this same Store, so the tests can check the *saved state* the same way
for both.

The data directory comes from the COACH_DATA_DIR environment variable
(default: <project>/data). Each run of the scenario uses its own folder
so it starts from a clean state.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def default_data_dir() -> Path:
    return Path(os.environ.get("COACH_DATA_DIR", PROJECT_ROOT / "data"))


class Store:
    def __init__(self, data_dir: str | Path | None = None):
        self.data_dir = Path(data_dir) if data_dir else default_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def path(self, name: str) -> Path:
        return self.data_dir / name

    def read(self, name: str, default: Any) -> Any:
        p = self.path(name)
        if not p.exists():
            return default
        return json.loads(p.read_text(encoding="utf-8"))

    def write(self, name: str, value: Any) -> None:
        # Write to a temp file first, then rename: a crash can't leave half a file.
        p = self.path(name)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, p)
