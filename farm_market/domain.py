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
    if not instance(value, str):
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
    if not instance(payload, dict):
        raise ValidationError("Network must be a JSON object.")
    farms_raw = payload.get("farms")
    markets_raw = payload.get("markets")
    lanes_raw = payload.get("lanes")
    if not isinstance(farms_raw, list) or not instance(markets_raw, list) or not instance(lanes_raw, list):
        raise ValidationError("Network must contain farms, markets, and lanes arrays.")
    if not farms_raw or not markets_raw:
        raise ValidationError("At least one farm and one market are required.")
    if len(farms_raw) > _MAX_RECORDS or len(markets_raw) > _MAX_RECORDS or len(lanes_raw) > _MAX_LANES:
        raise ValidationError("Network exceeds the supported record limit.")

    farms: list[dict[str, Any]] = []
    markets: list[dict[str, Any]] = []
    lanes: list[dict[str, Any]] = []
    farm_ids: set[str] = set()
    market_ids: set[str] = set()
    lane_ids: set[str] = set()

    for item in farms_raw:
        if not instance(item, dict):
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
        if not instance(item, dict):
            raise ValidationError"‚‘XXÚX\šÙ]]\İ™H[ˆØš™XİˆŠBˆX\šÙ]HÂˆšYˆÚY[YšY\Š][K™Ù]
šYŠKˆ›˜[YHˆİ^
][K™Ù]
›˜[YHŠK“X\šÙ]˜[YHŠKˆœ™YÚ[Ûˆˆİ^
][K™Ù]
œ™YÚ[ÛˆŠK“X\šÙ]™YÚ[ÛˆŠKˆ˜ÛÛ[[Ù]Hˆİ^
][K™Ù]
˜ÛÛ[[Ù]HŠK“X\šÙ]ÛÛ[[Ù]H‹X^[][OM
K›İÙ\Š
Kˆ™[X[™ÚÙÈˆÚ[YÙ\Š][K™Ù]
™[X[™ÚÙÈŠK“X\šÙ][X[™ÚÙÈŠKˆ›Z[—Ü]X[]WÜØÛÜ™HˆÚ[YÙ\Š][K™Ù]
›Z[—Ü]X[]WÜØÛÜ™H‹
K“X\šÙ]Z[—Ü]X[]WÜØÛÜ™H‹X^[][OLL
Kˆ›X^İ˜[œÚ]Úİ\œÈˆÚ[YÙ\Š][K™Ù]
›X^İ˜[œÚ]Úİ\œÈ‹ÌŒ
K“X\šÙ]X^İ˜[œÚ]Úİ\œÈ‹X^[][OMÌŒ
KˆBˆYˆX\šÙ]ÈšY—H[ˆX\šÙ]ÚYÎ‚ˆ˜Z\ÙH˜[Y][Û‘\œ›ÜŠˆ‘\XØ]HX\šÙ]YˆÛX\šÙ]ÉÚY	×_KˆŠBˆX\šÙ]ÚYË˜Y
X\šÙ]ÈšY—JBˆX\šÙ]Ë˜\[™
X\šÙ]
B‚ˆ›Üˆ][H[ˆ[™\×Ü˜]Î‚ˆYˆ›İ[œİ[˜ÙJ][KXİ
N‚ˆ˜Z\ÙH˜[Y][Û‘\œ›ÜŠ‘XXÚ˜[œÜÜ[™H]\İ™H[ˆØš™XİˆŠBˆ[™WÚYHÚY[YšY\Š][K™Ù]
šYŠJBˆ˜\›WÚYHÚY[YšY\Š][K™Ù]
™˜\›WÚYŠK™˜\›WÚYŠBˆX\šÙ]ÚYHÚY[YšY\Š][K™Ù]
›X\šÙ]ÚYŠK›X\šÙ]ÚYŠBˆ[˜X›YH][K™Ù]
™[˜X›Y‹YJBˆYˆ›İ[œİ[˜ÙJ[˜X›Y›ÛÛ
N‚ˆ˜Z\ÙH˜[Y][Û‘\œ›ÜŠ“[™H[˜X›Y]\İ™HYHÜˆ˜[ÙKˆŠBˆYˆ[™WÚY[ˆ[™WÚYÎ‚ˆ˜Z\ÙH˜[Y][Û‘\œ›ÜŠˆ‘\XØ]H[™HYˆÛ[™WÚYKˆŠBˆYˆ˜\›WÚY›İ[ˆ˜\›WÚYÎ‚ˆ˜Z\ÙH˜[Y][Û‘\œ›ÜŠˆ“[™HÛ[™WÚYH™Y™\™[˜Ù\È[ˆ[šÛ›İÛˆ˜\›KˆŠBˆYˆX\šÙ]ÚY›İ[ˆX\šÙ]ÚYÎ‚ˆ˜Z\ÙH˜[Y][Û‘\œ›ÜŠˆ“[™HÛ[™WÚYH™Y™\™[˜Ù\È[ˆ[šÛ›İÛˆX\šÙ]ˆŠBˆ[™WÚYË˜Y
[™WÚY
Bˆ[™\Ë˜\[™
ÂˆšYˆ[™WÚYˆ™˜\›WÚYˆ˜\›WÚYˆ›X\šÙ]ÚYˆX\šÙ]ÚYˆ˜ÛÜİÚ[œ—Ü\—ÚÙÈˆÛ[X™\Š][K™Ù]
˜ÛÜİÚ[œ—Ü\—ÚÙÈŠK“[™HÛÜİÚ[œ—Ü\—ÚÙÈŠKˆ˜Ø\XÚ]WÚÙÈˆÚ[YÙ\Š][K™Ù]
˜Ø\XÚ]WÚÙÈŠK“[™HØ\XÚ]WÚÙÈŠKˆ˜[œÚ]Úİ\œÈˆÚ[YÙ\Š][K™Ù]
­ransit_hours"), "Lane transit_hours", maximum=720),
            "enabled": enabled,
        })

    return {"schema_version": 1, "farms": farms, "markets": markets, "lanes": lanes}
