"""Domain validation for farm, market, and transport network records."""

from __future__ import annotations

import math
import re
from typing import Any


class ValidationError(ValueError):
    """Raised when a submitted network record violates the domain contract."""


_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{1,39}$")
_MAX_RECORDS = 500
_MAX_LANES = 2_000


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


def validate_network(payload: Any) -> dict[str, Any]:
    """Validate and normalize a full network document."""
    if not isinstance(payload, dict):
        raise ValidationError("Network must be a JSON object.")
    farms_raw = payload.get("farms")
    markets_raw = payload.get("markets")
    lanes_raw = payload.get("lanes")
    if not isinstance(farms_raw, list) or not isinstance(markets_raw, list) or not isinstance(lanes_raw, list):
        raise ValidationError("Network must contain farms, markets, and lanes arrays.")
    if not farms_raw or not markets_raw:
        raise ValidationError("At least one farm and one market are required.")
    if len(farms_raw) > _MAX_RECORDS or len(markets_raw) > _MAX_RECORDS or len(lanes_raw) > _MAX_LANES:
        raise ValidationError("Network exceeds the supported record limits.")

    farms: list[dict[str, Any]] = []
    markets: list[dict[str, Any]] = []
    lanes: list[dict[str, Any]] = []
    farm_ids: set[str] = set()
    market_ids: set[str] = set()
    lane_ids: set[str] = set()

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
        lanes.append({
            "id": lane_id,
            "farm_id": farm_id,
            "market_id": market_id,
            "cost_inr_per_kg": _number(item.get("cost_inr_per_kg"), "Lane cost_inr_per_kg"),
            "capacity_kg": _integer(item.get("capacity_kg"), "Lane capacity_kg"),
            "transit_hours": _integer(item.get("transit_hours"), "Lane transit_hours", maximum=720),
            "enabled": enabled,
        })

    return {"schema_version": 1, "farms": farms, "markets": markets, "lanes": lanes}
