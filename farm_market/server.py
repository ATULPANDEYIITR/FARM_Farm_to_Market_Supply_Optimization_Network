"""Hardened standard-library HTTP API and static dashboard server."""

from __future__ import annotations

import csv
import io
import json
import mimetypes
import re
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from . import __version__
from .audit import AuditLog
from .domain import ValidationError
from .optimizer import optimize_network
from .scenarios import compare_scenarios
from .forecast import forecast_demand
from .perishability import optimize_perishable_network
from .store import NetworkStore, RecordConflict, RecordNotFound

_MAX_BODY_BYTES = 256 * 1024
_STATIC_FILES = {"/": "index.html", "/index.html": "index.html", "/styles.css": "styles.css", "/app.js": "app.js"}
_RESOURCE_PATH = re.compile(r"^/api/(farms|markets|lanes|lots|vehicles)/([a-z0-9_-]{2,40})$")


def dashboard_summary(network: dict[str, Any]) -> dict[str, Any]:
    supply = sum(item["available_kg"] for item in network["farms"])
    demand = sum(item["demand_kg"] for item in network["markets"])
    enabled_lanes = [lane for lane in network["lanes"] if lane["enabled"]]
    commodities = sorted({item["commodity"] for item in network["farms"]} |
                         {item["commodity"] for item in network["markets"]})
    return {
        "farms": len(network["farms"]),
        "markets": len(network["markets"]),
        "lanes": len(network["lanes"]),
        "enabled_lanes": len(enabled_lanes),
        "total_supply_kg": supply,
        "total_demand_kg": demand,
        "supply_coverage_pct": round(supply / demand * 100, 1) if demand else 100.0,
        "commodities": commodities,
        "supply_by_commodity": _aggregate(network["farms"], "available_kg"),
        "demand_by_commodity": _aggregate(network["markets"], "demand_kg"),
        "demo_data": True,
    }


def planning_summary(network: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    moment = now or datetime.now(timezone.utc)
    lots = network.get("lots", [])
    vehicles = network.get("vehicles", [])
    lot_rows = []
    expired_kg = 0
    expiring_24h_kg = 0
    for lot in lots:
        harvested = datetime.fromisoformat(lot["harvested_at"]).astimezone(timezone.utc)
        age_hours = max(0.0, (moment - harvested).total_seconds() / 3600)
        remaining = lot["shelf_life_hours"] - age_hours
        if remaining <= 0:
            expired_kg += lot["quantity_kg"]
        elif remaining <= 24:
            expiring_24h_kg += lot["quantity_kg"]
        lot_rows.append({
            "lot_id": lot["id"], "farm_id": lot["farm_id"], "commodity": lot["commodity"],
            "quantity_kg": lot["quantity_kg"], "age_hours": round(age_hours, 1),
            "remaining_shelf_life_hours": round(remaining, 1),
            "expired": remaining <= 0,
            "required_storage": lot["required_storage"],
        })
    enabled_vehicles = [vehicle for vehicle in vehicles if vehicle["enabled"]]
    total_trip_capacity = sum(vehicle["capacity_kg"] * vehicle["available_trips"] for vehicle in enabled_vehicles)
    return {
        "schema_version": network.get("schema_version", 2),
        "inventory_lot_count": len(lots),
        "inventory_lot_quantity_kg": sum(lot["quantity_kg"] for lot in lots),
        "expired_inventory_kg": expired_kg,
        "expiring_within_24h_kg": expiring_24h_kg,
        "vehicle_count": len(vehicles),
        "enabled_vehicle_count": len(enabled_vehicles),
        "refrigerated_vehicle_count": sum(1 for vehicle in enabled_vehicles if vehicle["refrigerated"]),
        "available_trip_capacity_kg": total_trip_capacity,
        "lots": lot_rows,
    }


def _csv_cell(value: Any) -> Any:
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t")):
        return "'" + value
    return value


def _aggregate(records: list[dict[str, Any]], quantity_key: str) -> list[dict[str, Any]]:
    values: dict[str, int] = {}
    for record in records:
        key = record["commodity"]
        values[key] = values.get(key, 0) + record[quantity_key]
    return [{"commodity": key, "quantity_kg": values[key]} for key in sorted(values)]


def create_handler(store: NetworkStore, web_directory: Path) -> type[BaseHTTPRequestHandler]:
    web_root = Path(web_directory).resolve()
    audit_log = AuditLog(store.data_file.parent / "audit.jsonl")

    class FarmRequestHandler(BaseHTTPRequestHandler):
        server_version = "FARM/1.1"
        sys_version = ""

        def log_message(self, format_string: str, *args: Any) -> None:
            super().log_message(format_string, *args)

        def _security_headers(self) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                             "script-src 'self'; connect-src 'self'; object-src 'none'; "
                             "base-uri 'self'; frame-ancestors 'none'")

        def _send(self, status: int, body: bytes, content_type: str, *, no_store: bool = True,
                  extra_headers: dict[str, str] | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store" if no_store else "public, max-age=300")
            self._security_headers()
            for header_name, header_value in (extra_headers or {}).items():
                self.send_header(header_name, header_value)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8")

        def _error(self, status: int, message: str) -> None:
            self._json(status, {"error": message})

        def _audit(self, action: str, resource_type: str, resource_id: str | None = None) -> bool:
            try:
                audit_log.record(action, resource_type, resource_id)
                return True
            except OSError:
                return False

        def _mutation_response(self, status: int, payload: dict[str, Any], audit_recorded: bool) -> None:
            payload["audit_recorded"] = audit_recorded
            if not audit_recorded:
                payload["audit_warning"] = "The data change succeeded, but the local audit event could not be written."
            self._json(status, payload)

        def _read_json(self) -> Any:
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                raise RequestProblem(415, "Content-Type must be application/json.")
            raw_length = self.headers.get("Content-Length")
            if raw_length is None:
                raise RequestProblem(411, "Content-Length is required.")
            try:
                length = int(raw_length)
            except ValueError as exc:
                raise RequestProblem(400, "Content-Length must be a whole number.") from exc
            if length < 0 or length > _MAX_BODY_BYTES:
                raise RequestProblem(413, "Request body exceeds the 256 KB limit.")
            try:
                return json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise RequestProblem(400, "Request body must contain valid UTF-8 JSON.") from exc

        def _check_origin(self) -> None:
            origin = self.headers.get("Origin")
            if not origin:
                return
            parsed = urlsplit(origin)
            if parsed.scheme not in {"http", "https"} or parsed.netloc.lower() != self.headers.get("Host", "").lower():
                raise RequestProblem(403, "Cross-origin requests are not allowed.")

        def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            parsed = urlsplit(self.path)
            path = parsed.path
            if path == "/api/health":
                self._json(200, {"status": "ok", "version": __version__})
                return
            if path == "/api/network":
                self._json(200, store.get())
                return
            if path == "/api/dashboard":
                self._json(200, dashboard_summary(store.get()))
                return
            if path == "/api/planning/summary":
                self._json(200, planning_summary(store.get()))
                return
            if path == "/api/exports/plan.csv":
                try:
                    query = parse_qs(parsed.query)
                    raw_penalty = query.get("freshness_penalty_inr_per_kg_hour", ["0.02"])[0]
                    try:
                        penalty = float(raw_penalty)
                    except ValueError as exc:
                        raise ValueError("Freshness penalty must be numeric.") from exc
                    result = optimize_network(store.get(), penalty)
                    output = io.StringIO(newline="")
                    writer = csv.writer(output, lineterminator="\r\n")
                    columns = [
                        "lane_id", "farm_id", "farm_name", "market_id", "market_name", "commodity",
                        "quantity_kg", "cost_inr_per_kg", "transit_hours", "transport_cost_inr",
                        "freshness_cost_inr", "modeled_cost_inr",
                    ]
                    writer.writerow(columns)
                    for allocation in result["allocations"]:
                        writer.writerow([_csv_cell(allocation.get(column, "")) for column in columns])
                    body = output.getvalue().encode("utf-8")
                    self._send(
                        200, body, "text/csv; charset=utf-8",
                        extra_headers={"Content-Disposition": 'attachment; filename="farm-shipment-plan.csv"'},
                    )
                    return
                except ValueError as exc:
                    self._error(400, str(exc))
                    return
            if path == "/api/audit":
                try:
                    query = parse_qs(parsed.query)
                    raw_limit = query.get("limit", ["50"])[0]
                    limit = int(raw_limit)
                    if not 1 <= limit <= 200:
                        raise ValueError
                except ValueError:
                    self._error(400, "Audit limit must be a whole number between 1 and 200.")
                    return
                self._json(200, {"events": audit_log.recent(limit), "limit": limit})
                return
            filename = _STATIC_FILES.get(path)
            if filename is None:
                self._error(404, "Resource not found.")
                return
            target = (web_root / filename).resolve()
            if target.parent != web_root or not target.is_file():
                self._error(404, "Dashboard asset not found.")
                return
            try:
                body = target.read_bytes()
            except OSError:
                self._error(500, "Could not read dashboard asset.")
                return
            content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
            self._send(200, body, f"{content_type}; charset=utf-8", no_store=False)

        def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            path = urlsplit(self.path).path
            try:
                self._check_origin()
                payload = self._read_json()
                if path == "/api/optimize":
                    if not isinstance(payload, dict):
                        raise ValidationError("Optimization request must be a JSON object.")
                    result = optimize_network(store.get(), payload.get("freshness_penalty_inr_per_kg_hour", 0.02))
                    self._json(200, result)
                    return
                if path == "/api/scenarios":
                    if not isinstance(payload, dict):
                        raise ValidationError("Scenario request must be a JSON object.")
                    result = compare_scenarios(store.get(), payload.get("freshness_penalties"))
                    self._json(200, result)
                    return
                if path == "/api/forecast":
                    if not isinstance(payload, dict):
                        raise ValidationError("Forecast request must be a JSON object.")
                    result = forecast_demand(
                        payload.get("observations"),
                        payload.get("horizon_periods", 3),
                        payload.get("window", 6),
                    )
                    self._json(200, result)
                    return
                if path == "/api/perishability/optimize":
                    if not isinstance(payload, dict):
                        raise ValidationError("Perishability request must be a JSON object.")
                    result = optimize_perishable_network(
                        store.get(),
                        planning_at=payload.get("planning_at"),
                        freshness_penalty_inr_per_kg_hour=payload.get("freshness_penalty_inr_per_kg_hour", 0.02),
                    )
                    self._json(200, result)
                    return
                if path in {"/api/farms", "/api/markets", "/api/lanes", "/api/lots", "/api/vehicles"}:
                    collection = path.rsplit("/", 1)[1]
                    network = store.add(collection, payload)
                    record_id = payload.get("id") if isinstance(payload, dict) else None
                    audit_recorded = self._audit("create", collection[:-1], record_id)
                    self._mutation_response(201, {"network": network}, audit_recorded)
                    return
                if path == "/api/reset":
                    if payload not in ({}, None):
                        raise ValidationError("Reset request body must be an empty object.")
                    network = store.reset()
                    audit_recorded = self._audit("reset", "network")
                    self._mutation_response(200, {"network": network}, audit_recorded)
                    return
                self._error(404, "Resource not found.")
            except RequestProblem as exc:
                self._error(exc.status, str(exc))
            except RecordNotFound as exc:
                self._error(404, str(exc))
            except RecordConflict as exc:
                self._error(409, str(exc))
            except ValidationError as exc:
                self._error(400, str(exc))
            except ValueError as exc:
                self._error(400, str(exc))
            except (OSError, RuntimeError) as exc:
                self._error(500, f"The operation could not be completed: {exc}")

        def do_PATCH(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            try:
                self._check_origin()
                payload = self._read_json()
                match = _RESOURCE_PATH.fullmatch(urlsplit(self.path).path)
                if not match:
                    self._error(404, "Record resource not found.")
                    return
                collection, record_id = match.groups()
                record = store.update(collection, record_id, payload)
                audit_recorded = self._audit("update", collection[:-1], record_id)
                self._mutation_response(200, {"record": record}, audit_recorded)
            except RequestProblem as exc:
                self._error(exc.status, str(exc))
            except RecordNotFound as exc:
                self._error(404, str(exc))
            except RecordConflict as exc:
                self._error(409, str(exc))
            except ValidationError as exc:
                self._error(400, str(exc))
            except ValueError as exc:
                self._error(400, str(exc))
            except (OSError, RuntimeError) as exc:
                self._error(500, f"The operation could not be completed: {exc}")

        def do_DELETE(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            try:
                self._check_origin()
                match = _RESOURCE_PATH.fullmatch(urlsplit(self.path).path)
                if not match:
                    self._error(404, "Record resource not found.")
                    return
                collection, record_id = match.groups()
                removed = store.remove(collection, record_id)
                audit_recorded = self._audit("delete", collection[:-1], record_id)
                self._mutation_response(200, {"deleted": removed}, audit_recorded)
            except RequestProblem as exc:
                self._error(exc.status, str(exc))
            except RecordNotFound as exc:
                self._error(404, str(exc))
            except RecordConflict as exc:
                self._error(409, str(exc))
            except ValidationError as exc:
                self._error(400, str(exc))
            except ValueError as exc:
                self._error(400, str(exc))
            except (OSError, RuntimeError) as exc:
                self._error(500, f"The operation could not be completed: {exc}")

        def do_OPTIONS(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            self._error(405, "Method not allowed.")

        def do_PUT(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            self._error(405, "Method not allowed.")

        def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
            del explain
            try:
                self._error(code, message or "Request could not be completed.")
            except (BrokenPipeError, ConnectionResetError):
                pass

    return FarmRequestHandler


class RequestProblem(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


class FarmHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def build_server(host: str, port: int, store: NetworkStore, web_directory: Path) -> FarmHTTPServer:
    return FarmHTTPServer((host, port), create_handler(store, web_directory))
