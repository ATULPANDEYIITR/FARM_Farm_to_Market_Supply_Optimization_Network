"""FARM command-line entry point."""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import sys
from pathlib import Path
from typing import Sequence

from farm_market import __version__
from farm_market.optimizer import optimize_network
from farm_market.perishability import optimize_perishable_network
from farm_market.server import build_server
from farm_market.store import NetworkStore

ROOT = Path(__file__).resolve().parent
SEED_FILE = ROOT / "farm_market" / "data" / "demo_network.json"
WEB_DIRECTORY = ROOT / "web"


def _store() -> NetworkStore:
    configured = os.environ.get("FARM_DATA_FILE", "var/network.json")
    data_file = Path(configured).expanduser()
    if not data_file.is_absolute():
        data_file = ROOT / data_file
    return NetworkStore(data_file, SEED_FILE)


def _is_loopback(host: str) -> bool:
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="FARM farm-to-market supply planning network")
    parser.add_argument("--version", action="version", version=f"FARM {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)
    serve = subparsers.add_parser("serve", help="start the local dashboard and API")
    serve.add_argument("--host", default=os.environ.get("FARM_HOST", "127.0.0.1"))
    serve.add_argument("--port", type=int, default=int(os.environ.get("FARM_PORT", "8080")))
    subparsers.add_parser("optimize", help="run the aggregate network optimization and print JSON")
    perishable = subparsers.add_parser("perishable-optimize", help="run lot, shelf-life, and fleet-aware planning")
    perishable.add_argument("--planning-at", help="timezone-aware ISO-8601 planning timestamp")
    perishable.add_argument("--freshness-penalty", type=float, default=0.02)
    subparsers.add_parser("check", help="validate data and print a concise readiness report")
    subparsers.add_parser("reset", help="restore the synthetic demonstration network")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    if args.command == "serve":
        if not 1 <= args.port <= 65535:
            print("FARM_PORT must be between 1 and 65535.", file=sys.stderr)
            return 2
        if not _is_loopback(args.host) and os.environ.get("FARM_ALLOW_REMOTE") != "1":
            print("Refusing remote binding. Set FARM_ALLOW_REMOTE=1 only on a trusted network.", file=sys.stderr)
            return 2
        server = build_server(args.host, args.port, _store(), WEB_DIRECTORY)
        print(f"FARM {__version__} dashboard: http://{args.host}:{args.port}")
        print("Press Ctrl+C to stop. Data is saved locally.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down FARM.")
        finally:
            server.server_close()
        return 0

    store = _store()
    if args.command == "optimize":
        print(json.dumps(optimize_network(store.get()), indent=2))
        return 0
    if args.command == "perishable-optimize":
        result = optimize_perishable_network(
            store.get(),
            planning_at=args.planning_at,
            freshness_penalty_inr_per_kg_hour=args.freshness_penalty,
        )
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "check":
        network = store.get()
        result = optimize_network(network)
        perishable_result = None
        if network.get("lots") and network.get("vehicles"):
            perishable_result = optimize_perishable_network(network)
        print(json.dumps({
            "status": "ready",
            "version": __version__,
            "schema_version": network["schema_version"],
            "farms": len(network["farms"]),
            "markets": len(network["markets"]),
            "lanes": len(network["lanes"]),
            "inventory_lots": len(network["lots"]),
            "inventory_lot_quantity_kg": sum(item["quantity_kg"] for item in network["lots"]),
            "fleet_vehicles": len(network["vehicles"]),
            "enabled_fleet_vehicles": sum(1 for item in network["vehicles"] if item["enabled"]),
            "demo_data": True,
            "optimization_status": result["status"],
            "demand_fulfillment_pct": result["fulfillment_pct"],
            "perishable_plan_status": perishable_result["status"] if perishable_result else "not_configured",
            "perishable_fleet_unassigned_kg": perishable_result["vehicle_unassigned_kg"] if perishable_result else 0,
        }, indent=2))
        return 0
    if args.command == "reset":
        store.reset()
        print("Demonstration network restored.")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
