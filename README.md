# FARM | Farm-to-Market Supply Optimization Network

FARM is a local-first operations workspace for coordinating farm supply, market demand, and transport capacity. It turns a small logistics network into a transparent shipment plan using a deterministic capacitated minimum-cost-flow optimizer.

> **Synthetic-data notice:** The included Uttar Pradesh-focused farms, markets, costs, transit times, and quality scores are invented demonstration records. Recommendations are planning outputs only. FARM does not connect to live commodity markets, freight providers, traffic, weather, payments, or dispatch systems.

## Capabilities

- **Network intelligence:** Available inventory, demand, aggregate supply coverage, commodity mix, and enabled transport links.
- **Time-phased demand baseline:** Damped-trend forecasts from ordered demand observations, with residual-based planning ranges and explicit model caveats.
- **Harvest traceability:** Inventory lots with harvest timestamp, quantity, shelf life, quality decay, storage requirement and procurement cost.
- **Perishability-aware allocation:** Lot-to-market allocation rejects expired lots, routes that exceed remaining shelf life, and routes whose estimated arrival quality falls below buyer requirements.
- **Fleet feasibility:** Assigns eligible vehicle trips by earliest expiry and estimated trip cost, reporting any unassigned volume. This is a transparent heuristic, not a globally optimal vehicle-routing solver.
- **Financial planning:** Indicative procurement, line-haul, fleet operating cost, expected revenue and margin when market sale-price assumptions are complete and every planned kilogram has an assigned vehicle trip.
- **Farm and market registry:** Create farm supply and market demand records with quality, transit constraints and expected sale-price assumptions.
- **Transport corridors:** Connect origins to destinations with capacity, distance, estimated cost per kilogram, transit time, and enabled/paused state.
- **Fleet registry:** Maintain vehicle payload capacity, trip availability, distance limits, transit limits, refrigerated capability and operating-cost assumptions.
- **Shipment optimization:** Allocate integer kilograms to minimize transport cost plus a configurable freshness penalty while respecting supply, demand, lane capacity, commodity match, farm quality, and market transit limits.
- **Shortfall and feasibility reporting:** Inspect unfilled demand, unused farm supply, market-level bottlenecks, and route eligibility explanations.
- **Scenario sensitivity:** Compare up to eight freshness-penalty scenarios against one fixed network snapshot, including shipped volume, transport cost, fulfilment, transit time, and route changes. The synthetic tomato network includes a parallel priority corridor so the demonstration visibly responds to a faster-delivery preference.
- **Full record lifecycle:** Update and delete farms, markets, and transport lanes with referential-integrity checks. Farms and markets cannot be deleted while transport lanes still reference them.
- **Local audit history:** Record create, update, delete, and reset events in a restricted-permission JSONL file without copying full record payloads into the audit trail.
- **Local persistence:** Save edits in an operator-controlled JSON workspace using atomic replacement. Restore the demonstration dataset at any time.
- **Native reference:** Build a standalone C++17 minimum-cost-flow example with CMake and CTest.
- **No runtime package installs:** The Python service uses only the Python standard library. The dashboard uses plain HTML, CSS, and JavaScript.

## Requirements

- Python 3.11 or newer.
- CMake 3.20+ and a C++17 compiler for the native reference solver.
- Node.js 22+ only for the JavaScript syntax check; it is not needed to run the dashboard.
- Docker Engine and the Compose plugin for optional container deployment.

## Quick start

### Windows PowerShell

~~~powershell
py -3 main.py check
py -3 main.py serve
~~~

Open http://127.0.0.1:8080 and stop the server with Ctrl+C.

### Linux / macOS

~~~bash
python3 main.py check
python3 main.py serve
~~~

Open http://127.0.0.1:8080.

The first run creates the local data file at var/network.json from the bundled demonstration network. Operator changes survive restarts. The local var directory is excluded from Git.

## Command-line operations

~~~bash
python3 main.py check
python3 main.py optimize
python3 main.py perishable-optimize --planning-at 2026-12-24T06:00:00Z
python3 main.py reset
python3 main.py serve
python3 main.py --version
~~~

## Configuration

FARM does not parse .env files itself. Copy .env.example as a reference, then export variables in your shell or deployment environment.

| Variable | Default | Purpose |
|---|---|---|
| FARM_HOST | 127.0.0.1 | Server bind address. |
| FARM_PORT | 8080 | TCP port, from 1 through 65535. |
| FARM_DATA_FILE | var/network.json | Local JSON workspace path. Relative paths resolve from the repository root. |
| FARM_ALLOW_REMOTE | 0 | Must be 1 to permit a non-loopback bind. This does not add authentication. |
| FARM_PUBLISH_PORT | 8080 | Optional host port for Docker Compose; published on loopback only. |

PowerShell example:

~~~powershell
$env:FARM_PORT = "8080"
$env:FARM_DATA_FILE = "var/network.json"
py -3 main.py serve
~~~

Linux/macOS example:

~~~bash
FARM_PORT=8080 FARM_DATA_FILE=var/network.json python3 main.py serve
~~~

The default loopback binding is deliberate. Do not set FARM_ALLOW_REMOTE=1 on a public interface. The service has no user authentication, authorization, TLS termination, or multi-tenant isolation. See SECURITY.md before deployment.

## Optimization model

The Python optimizer builds a directed residual graph containing source, farm, market, and sink nodes. Successive shortest augmenting paths with reduced-cost potentials produce a minimum-cost allocation for feasible integer flow.

For each eligible lane, the per-kilogram objective is:

~~~text
transport cost + (transit hours × freshness penalty)
~~~

A lane is eligible only when it is enabled, has positive capacity, connects the same commodity, meets the market minimum quality score, and stays within the market's maximum transit time. Farm supply, lane capacity, and market demand are hard upper bounds. The default freshness penalty is INR 0.02 per kg-hour and can be changed in the Optimizer view or API.

The engine maximizes feasible demand fulfilment, then minimizes the objective cost for that flow. Partial results are valid outcomes and include market shortfalls. Each result also includes lane eligibility reasons, market-level feasibility explanations, commodity cost summaries, and a machine-readable description of the optimization objective. Costs are estimates based on local assumptions, not carrier quotations.

The separate perishable planner allocates traceable lots rather than aggregate farm stock. It accounts for harvest age, remaining shelf life, estimated quality decay and storage compatibility. Its fleet stage assigns vehicle trips using an earliest-expiry-first heuristic and reports fleet shortfalls; it is not a globally optimal multi-vehicle routing or scheduling solver. The demand forecast is a transparent damped-trend baseline, not a seasonality-aware ML forecast. Margin is calculated only when all markets with allocated volume have expected sale prices configured and fleet assignment has no unassigned volume. If fleet capacity is short, the plan withholds the financial projection. These planning features do not create dispatch orders.

## API reference

All API endpoints are same-origin JSON endpoints. Record mutations generate local audit events. If the data change succeeds but the audit file cannot be written, the API returns the successful result with an explicit audit warning.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /api/health | Service health and application version. |
| GET | /api/dashboard | Aggregate KPIs and commodity summaries. |
| GET | /api/planning/summary | Lot ageing, expired/near-expiry volume and fleet trip capacity. |
| GET | /api/network | Current farms, markets, and lanes. |
| GET | /api/audit?limit=50 | Most recent local create, update, delete, and reset events (limit 1–200). |
| GET | /api/exports/plan.csv | Download the current optimized allocation as CSV. Optional freshness-penalty query parameter uses the current optimizer model. |
| POST | /api/optimize | Generate a shipment plan. Optional JSON contains freshness_penalty_inr_per_kg_hour. |
| POST | /api/scenarios | Compare 2–8 unique freshness_penalties against one network snapshot. |
| POST | /api/forecast | Forecast sequential demand observations; accepts observations, horizon_periods and window. |
| POST | /api/perishability/optimize | Allocate lots with shelf-life and arrival-quality constraints, then produce a heuristic fleet manifest. |
| POST | /api/farms | Add a farm record. |
| POST | /api/markets | Add a market record. |
| POST | /api/lanes | Add a transport lane. |
| POST | /api/lots | Add a traceable inventory lot. |
| POST | /api/vehicles | Add a fleet vehicle. |
| POST | /api/reset | Restore demo records; request body must be an empty object. |
| PATCH | /api/farms/{id} | Update editable farm fields; IDs cannot be changed. |
| PATCH | /api/markets/{id} | Update editable market fields; IDs cannot be changed. |
| PATCH | /api/lanes/{id} | Update editable transport lane fields. |
| PATCH | /api/lots/{id} | Update an inventory lot. Lot totals cannot exceed farm stock. |
| PATCH | /api/vehicles/{id} | Update vehicle capability and availability. |
| DELETE | /api/farms/{id} | Delete an unreferenced farm. Referenced farms return HTTP 409. |
| DELETE | /api/markets/{id} | Delete an unreferenced market. Referenced markets return HTTP 409. |
| DELETE | /api/lanes/{id} | Delete a transport lane. |
| DELETE | /api/lots/{id} | Delete an inventory lot. |
| DELETE | /api/vehicles/{id} | Delete a vehicle.

Mutation requests require Content-Type: application/json. Bodies are limited to 256 KB. Validation failures return HTTP 400 with a JSON error. Unsupported routes return 404, and unsupported methods return 405. The server does not enable cross-origin access.

## Architecture

~~~text
main.py                         CLI entry point and local server startup
farm_market/
  domain.py                     canonical validation and normalization
  optimizer.py                  min-cost-flow allocator and constraint diagnostics
  scenarios.py                  freshness sensitivity comparison
  forecast.py                   damped-trend demand baseline
  perishability.py              lot allocation and fleet feasibility
  audit.py                      append-only local JSONL event history
  store.py                      thread-safe atomic JSON persistence
  server.py                     HTTP API, safe static serving, response headers
  data/demo_network.json        synthetic starter network
web/
  index.html                    accessible application shell
  styles.css                    responsive dashboard design
  app.js                        API client and interactive views
main.cpp                        standalone C++17 optimizer reference
CMakeLists.txt                  native build and CTest integration
tests/                           validation, optimizer, store, API, and CLI tests
.github/workflows/ci.yml        Python, frontend, native, and container CI
Dockerfile                      non-root application image
docker-compose.yml              loopback-only container deployment
~~~

## FARM 2.0 planning model

The network schema is version 2 and upgrades older version-1 files when they are loaded. Version 2 adds `lots`, `vehicles`, lane distance and expected market sale price. Older version-1 files remain readable; missing advanced collections default to empty arrays. A perishable plan requires inventory lots and eligible fleet vehicles to be registered.

The perishable planner uses the supplied planning timestamp (UTC ISO-8601; current UTC time by default) to calculate lot age and remaining shelf life. Quality at arrival is estimated using each lot's quality-decay points per day. The flow stage respects lot quantity, lane capacity, market demand, commodity, minimum quality and shelf-life constraints. The later fleet stage chooses eligible vehicles by earliest expiry and estimated trip cost, consuming the configured available-trip count. Candidate routes must also respect the buyer's maximum transit time. Frozen lots require freezer-capable vehicles; chilled lots accept chilled or frozen vehicles. If the fleet cannot cover an allocation, unassigned kilograms are reported explicitly by market. Inventory remaining is calculated from vehicle-assigned volume, not just the flow recommendation.

Expected sale price, procurement cost, line-haul rate and vehicle operating costs are operator inputs. Projected margin is an indicative calculation, not an accounting ledger or guaranteed realization. It is withheld when vehicle trips do not cover the complete recommended allocation. Freshness penalty and expiry-pressure indicators are optimization scores, not cash charges.

The forecast endpoint expects observations in chronological order with consistent period spacing. It applies a weighted recent level plus a damped linear trend. Planning ranges use historical residual variation and are not calibrated statistical confidence intervals. Annual seasonality, festivals, weather, price elasticity and market shocks are not modeled.

## Tests and native build

~~~bash
python3 -m compileall -q main.py farm_market tests
python3 -m unittest discover -v
node --check web/app.js

cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure
./build/farm_optimizer --demo
./build/farm_optimizer --self-test
~~~

On Windows, the executable is typically build\Release\farm_optimizer.exe for multi-configuration generators or build\farm_optimizer.exe for single-configuration generators.

## Local Docker deployment

Docker Compose publishes the dashboard only on the host loopback interface and stores operator changes in a named volume.

~~~bash
docker compose up --build -d
docker compose ps
docker compose logs -f farm
docker compose down
~~~

Open http://127.0.0.1:8080. Running docker compose down preserves the data volume. Do not use docker compose down -v unless you intend to permanently remove the local workspace. Set FARM_PUBLISH_PORT before startup to change the host-side port.

## Troubleshooting

- **Port already in use:** Change FARM_PORT for a local server or FARM_PUBLISH_PORT for Docker publishing.
- **Remote bind refused:** Keep the loopback default or deliberately set FARM_ALLOW_REMOTE=1 on a trusted private network. This is not an authentication feature.
- **No shipments for a market:** Check commodity spelling, farm quality, market minimum quality, lane enabled state, lane capacity, and maximum transit hours.
- **Partial fulfilment:** Review market shortfalls and remaining farm supply. The solver does not invent supply or exceed declared lane capacity.
- **Data file cannot be loaded:** Check that FARM_DATA_FILE points to valid JSON matching the schema. Back up the file before manual repair; the original demo dataset remains bundled separately.
- **Container data permissions:** The image runs as UID/GID 10001. Ensure mounted data is writable by that user.
- **Browser API error:** Confirm the Python process or container health check is running and access the dashboard using the same host and port as the API.

## Production considerations

FARM is a decision-support prototype intended for local operation and further integration. A true internet-facing or multi-user rollout requires identity and role management, TLS, audit trails, backups, data encryption, monitoring, migration/versioning policy, verified freight tariffs, carrier/vehicle constraints, and operational integration tests. These systems are not fabricated or represented as implemented here.
