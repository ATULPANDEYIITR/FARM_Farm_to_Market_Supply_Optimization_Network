"""Small, hardened standard-library HTTP API and static dashboard server."""

from __future__ import annotations

import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import __version__
from .domain import ValidationError
from .optimizer import optimize_network
from .store import NetworkStore

_MAX_BODY_BYTES = 256 * 1024
_STATIC_FILES = {"/": "index.html", "/index.html": "index.html", "/styles.css": "styles.css", "/app.js": "app.js"}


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


def _aggregate(records: list[dict[str, Any]], quantity_key: str) -> list[dict[str, Any]]:
    values: dict[str, int] = {}
    for record in records:
        key = record["commodity"]
        values[key] = values.get(key, 0) + record[quantity_key]
    return [{"commodity": key, "quantity_kg": values[key]} for key in sorted(values)]


def create_handler(store: NetworkStore, web_directory: Path) -> type[BaseHTTPRequestHandler]:
    web_root = Path(web_directory).resolve()

    class FarmRequestHandler(BaseHTTPRequestHandler):
        server_version = "FARM/1.0"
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

        def _send(self, status: int, body: bytes, content_type: str, *, no_store: bool = True) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store" if no_store else "public, max-age=300")
            self._security_headers()
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8")

        def _error(self, status: int, message: str) -> None:
            self._json(status, {"error": message})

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
            path = urlsplit(self.path).path
            if path == "/api/health":
                self._json(200, {"status": "ok", "version": __version__})
                return
            if path == "/api/network":
                self._json(200, store.get())
                return
            if path == "/api/dashboard":
                self._json(200, dashboard_summary(store.get()))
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
                if path == "/api/farms":
                    self._json(201, {"network": store.add("farms", payload)})
                    return
                if path == "/api/markets":
                    self._json(201, {"network": store.add("markets", payload)})
                    return
                if path == "/api/lanes":
                    self._json(201, {"network": store.add("lanes", payload)})
                    return
                if path == "/api/reset":
                    if payload not in ({}, None):
                        raise ValidationError("Reset request body must be an empty object.")
                    self._json(200, {"network": store.reset()})
                    return
                self._error(404, "Resource not found.")
            except RequestProblem as exc:
                self._error(exc.status, str(exc))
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

        def do_DELETE(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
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
