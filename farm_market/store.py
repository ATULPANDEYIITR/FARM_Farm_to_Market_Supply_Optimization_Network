"""Thread-safe, atomic JSON persistence for FARM v2 network records."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from copy import deepcopy
from pathlib import Path
from typing import Any

from .domain import ValidationError, validate_network


class RecordNotFound(LookupError):
    """Raised when an operator targets a record that does not exist."""


class RecordConflict(ValueError):
    """Raised when a record cannot be changed without breaking references."""


_EDITABLE_FIELDS = {
    "farms": {"name", "region", "commodity", "available_kg", "quality_score"},
    "markets": {"name", "region", "commodity", "demand_kg", "min_quality_score", "max_transit_hours",
                "expected_sale_price_inr_per_kg"},
    "lanes": {"farm_id", "market_id", "cost_inr_per_kg", "capacity_kg", "transit_hours", "distance_km", "enabled"},
    "lots": {"farm_id", "commodity", "quantity_kg", "harvested_at", "shelf_life_hours", "quality_score",
             "quality_decay_points_per_day", "required_storage", "procurement_cost_inr_per_kg"},
    "vehicles": {"name", "capacity_kg", "cost_per_km_inr", "fixed_cost_per_trip_inr", "available_trips",
                 "max_distance_km", "max_transit_hours", "refrigerated", "storage_capability", "enabled"},
}


class NetworkStore:
    def __init__(self, data_file: Path, seed_file: Path) -> None:
        self.data_file = Path(data_file)
        self.seed_file = Path(seed_file)
        self._lock = threading.RLock()
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        if self.data_file.exists():
            self._network = self._read(self.data_file)
            self._write(self._network)  # Persist any schema migration and canonical defaults.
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
        if collection not in _EDITABLE_FIELDS:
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

    def update(self, collection: str, record_id: str, patch: Any) -> dict[str, Any]:
        if collection not in _EDITABLE_FIELDS:
            raise ValidationError("Unsupported network collection.")
        if not isinstance(patch, dict) or not patch:
            raise ValidationError("Update body must be a non-empty JSON object.")
        if "id" in patch or "schema_version" in patch:
            raise ValidationError("Record identifiers and schema versions cannot be changed.")
        unknown = set(patch) - _EDITABLE_FIELDS[collection]
        if unknown:
            raise ValidationError("Unsupported update fields: " + ", ".join(sorted(unknown)) + ".")
        normalized_patch = dict(patch)
        if collection == "vehicles":
            if "storage_capability" in normalized_patch and "refrigerated" not in normalized_patch:
                normalized_patch["refrigerated"] = normalized_patch["storage_capability"] in {"chilled", "frozen"}
            elif "refrigerated" in normalized_patch and "storage_capability" not in normalized_patch:
                normalized_patch["storage_capability"] = "chilled" if normalized_patch["refrigerated"] else "ambient"
        with self._lock:
            candidate = deepcopy(self._network)
            record = next((item for item in candidate[collection] if item["id"] == record_id), None)
            if record is None:
                raise RecordNotFound(f"{collection.rstrip('s').capitalize()} '{record_id}' was not found.")
            record.update(normalized_patch)
            validated = validate_network(candidate)
            updated = next(item for item in validated[collection] if item["id"] == record_id)
            self._write(validated)
            self._network = validated
            return deepcopy(updated)

    def remove(self, collection: str, record_id: str) -> dict[str, Any]:
        if collection not in _EDITABLE_FIELDS:
            raise ValidationError("Unsupported network collection.")
        with self._lock:
            candidate = deepcopy(self._network)
            record = next((item for item in candidate[collection] if item["id"] == record_id), None)
            if record is None:
                raise RecordNotFound(f"{collection.rstrip('s').capitalize()} '{record_id}' was not found.")
            if collection == "farms":
                linked_lanes = [lane["id"] for lane in candidate["lanes"] if lane["farm_id"] == record_id]
                linked_lots = [lot["id"] for lot in candidate["lots"] if lot["farm_id"] == record_id]
                if linked_lanes or linked_lots:
                    linked = linked_lanes[:5] + linked_lots[:5]
                    raise RecordConflict("Farm is referenced by inventory lots or transport lanes. Remove or reassign them first: " + ", ".join(linked) + ".")
            if collection == "markets":
                linked = [lane["id"] for lane in candidate["lanes"] if lane["market_id"] == record_id]
                if linked:
                    raise RecordConflict("Market is referenced by transport lanes. Remove or reassign them first: " + ", ".join(linked[:8]) + ".")
            if collection == "lots" and record_id not in {item["id"] for item in candidate["lots"]}:
                raise RecordNotFound(f"Inventory lot '{record_id}' was not found.")
            candidate[collection] = [item for item in candidate[collection] if item["id"] != record_id]
            if collection == "farms" and not candidate["farms"]:
                raise RecordConflict("At least one farm must remain in the network.")
            if collection == "markets" and not candidate["markets"]:
                raise RecordConflict("At least one market must remain in the network.")
            validated = validate_network(candidate)
            self._write(validated)
            self._network = validated
            return deepcopy(record)

    def reset(self) -> dict[str, Any]:
        seed = self._read(self.seed_file)
        with self._lock:
            self._write(seed)
            self._network = seed
            return deepcopy(self._network)
