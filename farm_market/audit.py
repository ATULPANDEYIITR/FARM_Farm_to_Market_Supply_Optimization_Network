"""Append-only local event history for operator-visible changes."""

from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class AuditLog:
    """Small JSONL event log. Events intentionally exclude record payloads and secrets."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def record(self, action: str, resource_type: str, resource_id: str | None = None) -> dict[str, Any]:
        event = {
            "event_id": uuid.uuid4().hex,
            "occurred_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "actor": "local-operator",
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
        }
        encoded = (json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        with self._lock:
            descriptor = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                os.write(descriptor, encoded)
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        return event

    def recent(self, limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 200))
        if not self.path.exists():
            return []
        try:
            with self._lock, self.path.open("rb") as handle:
                handle.seek(0, os.SEEK_END)
                size = handle.tell()
                handle.seek(max(0, size - 1024 * 1024), os.SEEK_SET)
                raw = handle.read().decode("utf-8", errors="replace")
        except OSError:
            return []
        lines = raw.splitlines()
        events: list[dict[str, Any]] = []
        for line in reversed(lines):
            try:
                event = json.loads(line)
                if isinstance(event, dict) and {"event_id", "occurred_at", "action", "resource_type"} <= event.keys():
                    events.append(event)
            except json.JSONDecodeError:
                continue
            if len(events) >= limit:
                break
        return events
