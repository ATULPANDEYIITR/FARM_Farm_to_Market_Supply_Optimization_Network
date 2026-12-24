"""Versioned, backwards-compatible validation for the FARM planning domain."""

from __future__ import annotations

import math
import re
from datetime import datetime
from typing import Any


class ValidationError(ValueError):
    """Raised when a submitted network record violates the domain contract."""


_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{1,39}$")
_MAX_RECORDS = 500
_MAX_LANES = 2_000
_MAX_LOTS = 10_000


def _text(value: Any, field: str, *, maximum: int = 80) -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be text.")
    result = value.strip()
    if not result or len(result) > maximum:
        raise ValidationError(f"{field} must contain 1 to {maximum} characters.")
    if any(ord(char) < 32 for char in result):
        raise ValidationError(f"{field} must not contain control characters.")
    return result


def _identifier(value: Any, field: str = "id") -> str:
    result = _text(value, field, maximum=40).lower()
    if not _ID_PATTERN.fullmatch(result):
        raise ValidationError(f"{field} must use lowercase letters, numbers, hyphens, or underscores.")
    return result


def _integer(value: Any, field: str, *, minimum: int = 0, maximum: int = 1_000_000_000) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field} must be a whole number.")
    if value < minimum or value > maximum:
        raise ValidationError(f"{field} must be between {minimum:,} and {maximum:,}.")
    return value


def _number(value: Any, field: str, *, minimum: float = 0.0, maximum: float = 1_000_000.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{field} must be a number.")
    result = float(value)
    if not math.isfinite(result) or result < minimum or result > maximum:
        raise ValidationError(f"{field} must be between {minimum:g} and {maximum:g}.")
    return round(result, 4)


def _timestamp(value: Any, field: str) -> str:
    raw = _text(value, field, maximum=40)
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(f"{field} must be a valid ISO-8601 timestamp.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValidationError(f"{field} must include a timezone.")
    return parsed.isoformat(timespec="seconds")


def validate_network(payload: Any) -> dict[str, Any]:
    """Validate and normalize a complete network; v1 files migrate to v2 in memory."""
    if not isinstance(payload, dict):
        raise ValidationError("Network must be a JSON object.")
    schema_version = payload.get("schema_version", 1)
    if isinstance(schema_version, bool) or schema_version not in {1, 2}:
        raise ValidationError("Unsupported network schema_version; supported versions are 1 and 2.")
    farms_raw = payload.get("farms")
    markets_raw = payload.get("markets")
    lanes_raw = payload.get("lanes")
    lots_raw = payload.get("lots", [])
    vehicles_raw = payload.get("vehicles", [])
    if not all(isinstance(value, list) for value in (farms_raw, markets_raw, lanes_raw, lots_raw, vehicles_raw)):
        raise ValidationError("Network must contain farms, markets, lanes, lots, and vehicles arrays.")
    if not farms_raw or not markets_raw:
        raise ValidationError("At least one farm and one market are required.")
    if (len(farms_raw) > _MAX_RECORDS or len(markets_raw) > _MAX_RECORDS
            or len(lanes_raw) > _MAX_LANES or len(lots_raw) > _MAX_LOTS
            or len(vehicles_raw) > _MAX_RECORDS):
        raise ValidationError("Network exceeds the supported record limits.")

    farms: list[dict[str, Any]] = []
    markets: list[dict[str, Any]] = []
    lanes: list[dict[str, Any]] = []
    lots: list[dict[str, Any]] = []
    vehicles: list[dict[str, Any]] = []
    farm_ids: set[str] = set()
    market_ids: set[str] = set()
    lane_ids: set[str] = set()
    lot_ids: set[str] = set()
    vehicle_ids: set[str] = set()

    for item in farms_raw:
        if not isinstance(item, dict):
            raise ValidationError("Each farm must be an object.")
        farm = {
            "id": _identifier(item.get("id")),
            "name": _text(item.get("name"), "Farm name"),
            "region": _text(item.get("region"), "Farm region"),
            "commodity": _text(item.get("commodity"), "Farm commodity", maximum=40).lower(),
            "available_kg": _integer(item.get("available_kg"), "Farm available_kg"),
            "quality_score": _integer(item.get("quality_score"), "Farm quality_score", maximum=100),
        }
        if farm["id"] in farm_ids:
            raise ValidationError(f"Duplicate farm id: {farm['id']}.")
        farm_ids.add(farm["id"])
        farms.append(farm)

    for item in markets_raw:
        if not isinstance(item, dict):
            raise ValidationError("Each market must be an object.")
        market = {
            "id": _identifier(item.get("id")),
            "name": _text(item.get("name"), "Market name"),
            "region": _text(item.get("region"), "Market region"),
            "commodity": _text(item.get("commodity"), "Market commodity", maximum=40).lower(),
            "demand_kg": _integer(item.get("demand_kg"), "Market demand_kg"),
            "min_quality_score": _integer(item.get("min_quality_score", 0), "Market min_quality_score", maximum=100),
            "max_transit_hours": _integer(item.get("max_transit_hours", 720), "Market max_transit_hours", maximum=720),
            "expected_sale_price_inr_per_kg": _number(item.get("expected_sale_price_inr_per_kg", 0), "Market expected_sale_price_inr_per_kg"),
        }
        if market["id"] in market_ids:
            raise ValidationError(f"Duplicate market id: {market['id']}.")
        market_ids.add(market["id"])
        markets.append(market)

    for item in lanes_raw:
        if not isinstance(item, dict):
            raise ValidationError("Each transport lane must be an object.")
        lane_id = _identifier(item.get("id"))
        farm_id = _identifier(item.get("farm_id"), "farm_id")
        market_id = _identifier(item.get("market_id"), "market_id")
        enabled = item.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ValidationError("Lane enabled must be true or false.")
        if lane_id in lane_ids:
            raise ValidationError(f"Duplicate lane id: {lane_id}.")
        if farm_id not in farm_ids:
            raise ValidationError(f"Lane {lane_id} references an unknown farm.")
        if market_id not in market_ids:
            raise ValidationError(f"Lane {lane_id} references an unknown market.")
        lane_ids.add(lane_id)
        transit_hours = _integer(item.get("transit_hours"), "Lane transit_hours", maximum=720)
        lanes.append({
            "id": lane_id,
            "farm_id": farm_id,
            "market_id": market_id,
            "cost_inr_per_kg": _number(item.get("cost_inr_per_kg"), "Lane cost_inr_per_kg"),
            "capacity_kg": _integer(item.get("capacity_kg"), "Lane capacity_kg"),
            "transit_hours": transit_hours,
            "distance_km": _number(item.get("distance_km", min(transit_hours * 40, 10_000)), "Lane distance_km", maximum=10_000),
            "enabled": enabled,
        })

    farm_by_id = {farm["id"]: farm for farm in farms}
    lot_totals: dict[str, int] = {}
    for item in lots_raw:
        if not isinstance(item, dict):
            raise ValidationError("Each inventory lot must be an object.")
        lot_id = _identifier(item.get("id"))
        farm_id = _identifier(item.get("farm_id"), "lot farm_id")
        if farm_id not in farm_ids:
            raise ValidationError(f"Inventory lot {lot_id} references an unknown farm.")
        if lot_id in lot_ids:
            raise ValidationError(f"Duplicate inventory lot id: {lot_id}.")
        lot_ids.add(lot_id)
        farm = farm_by_id[farm_id]
        commodity = _text(item.get("commodity", farm["commodity"]), "Lot commodity", maximum=40).lower()
        if commodity != farm["commodity"]:
            raise ValidationError(f"Inventory lot {lot_id} commodity does not match its farm.")
        required_storage = item.get("required_storage", "ambient")
        if not isinstance(required_storage, str) or required_storage not in {"ambient", "chilled", "frozen"}:
            raise ValidationError("Lot required_storage must be ambient, chilled, or frozen.")
        lot = {
            "id": lot_id,
            "farm_id": farm_id,
            "commodity": commodity,
            "quantity_kg": _integer(item.get("quantity_kg"), "Lot quantity_kg"),
            "harvested_at": _timestamp(item.get("harvested_at"), "Lot harvested_at"),
            "shelf_life_hours": _integer(item.get("shelf_life_hours"), "Lot shelf_life_hours", minimum=1, maximum=8760),
            "quality_score": _integer(item.get("quality_score", farm["quality_score"]), "Lot quality_score", maximum=100),
            "quality_decay_points_per_day": _number(item.get("quality_decay_points_per_day", 0), "Lot quality_decay_points_per_day", maximum=100),
            "required_storage": required_storage,
            "procurement_cost_inr_per_kg": _number(item.get("procurement_cost_inr_per_kg", 0), "Lot procurement_cost_inr_per_kg"),
        }
        lot_totals[farm_id] = lot_totals.get(farm_id, 0) + lot["quantity_kg"]
        lots.append(lot)
    for farm_id, total in lot_totals.items():
        if total > farm_by_id[farm_id]["available_kg"]:
            raise ValidationError(f"Inventory lots for farm {farm_id} exceed its available quantity.")

    for item in vehicles_raw:
        if not isinstance(item, dict):
            raise ValidationError("Each fleet vehicle must be an object.")
        vehicle_id = _identifier(item.get("id"))
        if vehicle_id in vehicle_ids:
            raise ValidationError(f"Duplicate vehicle id: {vehicle_id}.")
        legacy_refrigerated = item.get("refrigerated", False)
        enabled = item.get("enabled", True)
        storage_capability = item.get("storage_capability")
        if not isinstance(legacy_refrigerated, bool) or not isinstance(enabled, bool):
            raise ValidationError("Vehicle refrigerated and enabled fields must be true or false.")
        if storage_capability is None:
            storage_capability = "chilled" if legacy_refrigerated else "ambient"
        if not isinstance(storage_capability, str) or storage_capability not in {"ambient", "chilled", "frozen"}:
            raise ValidationError("Vehicle storage_capability must be ambient, chilled, or frozen.")
        refrigerated = storage_capability in {"chilled", "frozen"}
        if "refrigerated" in item and legacy_refrigerated != refrigerated:
            raise ValidationError("Vehicle refrigerated flag conflicts with storage_capability.")
        vehicle_ids.add(vehicle_id)
        vehicles.append({
            "id": vehicle_id,
            "name": _text(item.get("name"), "Vehicle name"),
            "capacity_kg": _integer(item.get("capacity_kg"), "Vehicle capacity_kg", minimum=1),
            "cost_per_km_inr": _number(item.get("cost_per_km_inr"), "Vehicle cost_per_km_inr"),
            "fixed_cost_per_trip_inr": _number(item.get("fixed_cost_per_trip_inr", 0), "Vehicle fixed_cost_per_trip_inr"),
            "available_trips": _integer(item.get("available_trips"), "Vehicle available_trips", maximum=100_000),
            "max_distance_km": _number(item.get("max_distance_km", 10_000), "Vehicle max_distance_km", maximum=10_000),
            "max_transit_hours": _integer(item.get("max_transit_hours", 720), "Vehicle max_transit_hours", maximum=720),
            "refrigerated": refrigerated,
            "storage_capability": storage_capability,
            "enabled": enabled,
        })

    return {
        "schema_version": 2,
        "farms": farms,
        "markets": markets,
        "lanes": lanes,
        "lots": lots,
        "vehicles": vehicles,
    }
