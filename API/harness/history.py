"""history.py - the conversation, persisted to disk, append-only.

The Messages API is stateless: every call must send the whole conversation.
We keep it in data/history/<session_id>.jsonl, one JSON record per line,
and we only ever APPEND lines, never rewrite them. That matters twice:
  - prompt caching is a prefix match, so an unchanged history stays cached;
  - Claude Opus 5.5 signs its thinking blocks together with everything
    before them. If an earlier message is edited, the API rejects the request.
    So assistant messages are stored exactly as the API returned them.

Compaction (compaction.py) does not delete lines either: it appends a
"compaction" marker. messages() returns only what comes after the last marker.
A fresh agent instance can call History(store, session_id) and continue
from the same point, because everything is on disk.
"""

from __future__ import annotations

import json
from typing import Any

from API.harness import get_logger
from shared.store import Store

log = get_logger(__file__)


def _to_plain(content: Any) -> Any:
    """SDK content blocks (pydantic objects) -> plain dicts, unchanged otherwise."""
    if isinstance(content, list):
        return [b.model_dump(mode="json", exclude_none=True) if hasattr(b, "model_dump") else b
                for b in content]
    return content


class History:
    def __init__(self, store: Store, session_id: str):
        self.session_id = session_id
        self.path = store.data_dir / "history" / f"{session_id}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._records: list[dict[str, Any]] = []
        if self.path.exists():
            with self.path.open(encoding="utf-8") as f:
                self._records = [json.loads(line) for line in f if line.strip()]
            log(f"loaded {len(self._records)} records from {self.path.name}")
        else:
            log(f"new conversation {self.path.name}")

    def _append(self, record: dict[str, Any]) -> None:
        self._records.append(record)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def append_message(self, role: str, content: Any) -> None:
        self._append({"kind": "message", "role": role, "content": _to_plain(content)})
        log(f"appended {role} message (#{len(self._records)})")

    def append_compaction(self, summary: str) -> None:
        self._append({"kind": "compaction", "summary": summary})
        log("appended compaction marker; older messages will no longer be sent")

    def last_summary(self) -> str | None:
        for record in reversed(self._records):
            if record["kind"] == "compaction":
                return record["summary"]
        return None

    def messages(self) -> list[dict[str, Any]]:
        """What gets sent to the API: every message after the last compaction marker."""
        start = 0
        for i, record in enumerate(self._records):
            if record["kind"] == "compaction":
                start = i + 1
        return [{"role": r["role"], "content": r["content"]}
                for r in self._records[start:] if r["kind"] == "message"]

    def __len__(self) -> int:
        return len(self._records)
