"""Thread-safe, atomic JSON persistence for the local network workspace."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from copy import deepcopy
from pathlib import Path
from typing import Any

from .domain import ValidationError, validate_network


class NetworkStore:
    def __init__(self, data_file: Path, seed_file: Path) -> None:
        self.data_file = Path(data_file)
        self.seed_file = Path(seed_file)
        self._lock = threading.RLock()
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        if self.data_file.exists():
            self._network = self._read(self.data_file)
        else:
            self._network = self._read(self.seed_file)
            self._write(self._network)

    @staticmethod
    def _read(path: Path) -> dict[str, Any]:
        try:
            with path.open("r", encoding="utf-8") as handle:
                return validate_network(json.load(handle))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Could not load network data from {path}: {exc}") from exc

    def _write(self, network: dict[str, Any]) -> None:
        validated = validate_network(network)
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.data_file.parent,
                                             prefix=".network-", suffix=".tmp", delete=False) as handle:
                temporary_path = handle.name
                json.dump(validated, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, self.data_file)
        except OSError:
            if temporary_path and os.path.exists(temporary_path):
                os.unlink(temporary_path)
            raise

    def get(self) -> dict[str, Any]:
        with self._lock:
            return deepcopy(self._network)

    def replace(self, payload: Any) -> dict[str, Any]:
        validated = validate_network(payload)
        with self._lock:
            self._write(validated)
            self._network = validated
            return deepcopy(self._network)

    def add(self, collection: str, item: dict[str, Any]) -> dict[str, Any]:
        if collection not in {"farms", "markets", "lanes"}:
            raise ValidationError("Unsupported network collection.")
        if not isinstance(item, dict):
            raise ValidationError("Record must be a JSON object.")
        with self._lock:
            candidate = deepcopy(self._network)
            candidate[collection].append(item)
            validated = validate_network(candidate)
            self._write(validated)
            self._network = validated
            return deepcopy(self._network)

    def reset(self) -> dict[str, Any]:
        seed = self._read(self.seed_file)
        with self._lock:
            self._write(seed)
            self._network = seed
            return deepcopy(self._network)
