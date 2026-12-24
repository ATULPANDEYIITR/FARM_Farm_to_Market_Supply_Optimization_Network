# Changelog

All notable project changes are recorded here.

## [2.0.0] - 2026-12-24

### Added

- Version-2 network schema with backwards-compatible version-1 workspace normalization and persisted migration.
- Traceable inventory lots with harvest timestamps, shelf life, quality decay, storage requirements and procurement-cost assumptions.
- Vehicle fleet records with payload, distance, transit, explicit ambient/chilled/frozen storage capability, trip availability and operating-cost constraints.
- Demand forecasting baseline using a weighted recent level and damped linear trend, with residual-based planning ranges and explicit limitations.
- Perishability-aware min-cost flow from inventory lots to markets, enforcing lot quantity, lane capacity, buyer demand, commodity, quality-at-arrival, market maximum transit and remaining shelf-life constraints.
- Earliest-expiry-first fleet trip assignment with eligible-vehicle selection, market-level fleet shortfalls and explicit unassigned-volume reporting.
- Financial projections are withheld when a fleet shortfall makes the shipment plan non-executable.
- Indicative financial projection for procurement, line-haul, fleet operating cost, sale revenue and margin when market price assumptions are complete.
- Advanced Planning dashboard view for forecasts, inventory-lot management, fleet registration and perishable shipment results.
- Planning summary endpoint for lot ageing, expiry and available fleet capacity.
- CLI command for fleet-aware perishable planning and expanded v2 readiness checks.
- Explicit ambient/chilled/frozen vehicle storage capability and frozen-lot compatibility checks.
- Automated tests for schema migration, lot integrity, forecast validation, perishability, vehicle compatibility and advanced UI controls.

### Changed

- Application version advanced to 2.0.0.
- Existing version-1 network files are normalized and persisted using the version-2 schema when loaded.
- The data workspace now captures expected market sale price and route distance.
- Documentation distinguishes optimization scores from actual operating expenses.

### Limitations

- Demand forecasts are statistical baselines, not seasonality-aware machine-learning predictions.
- Vehicle trip allocation is a heuristic overlay, not a globally optimal multi-vehicle routing/scheduling solver.
- All inventory, shelf-life, quality-decay, distance, fleet, procurement, line-haul and sale-price data are operator assumptions.
- FARM does not provide dispatch confirmation, live vehicle tracking, live traffic, weather, market-price feeds or payment execution.

## [1.1.0] - 2026-12-24

### Added

- Scenario sensitivity analysis across multiple freshness-penalty assumptions using one consistent network snapshot, demonstrated by an alternate faster tomato corridor.
- Route eligibility diagnostics identifying disabled lanes, zero capacity, commodity mismatches, quality failures, transit violations, and unavailable supply or demand.
- Market feasibility explanations, commodity-level cost summaries, and optimizer objective transparency.
- Full update/delete lifecycle for farms, markets, and transport lanes with referential-integrity protection.
- Responsive record editor, delete confirmations, scenario comparison table, and recent activity timeline.
- Append-only local JSONL audit history for successful create, update, delete, and reset operations.
- Spreadsheet-safe shipment-plan CSV export, including lane, farm, market, quantity, transit, and cost fields.
- Automated tests for scenarios, route explanations, record lifecycle, API conflicts, and audit history.

### Changed

- Application version advanced to 1.1.0.
- Optimizer output now explains the constraints and model assumptions behind its recommendations.

### Security and operational notes

- Audit records contain event metadata rather than full record payloads.
- Record IDs and schema versions remain immutable through update operations.
- Farms and markets referenced by a transport lane cannot be deleted until the lane is removed or reassigned.
- Scenario modeled totals use scenario-specific freshness penalties and must not be treated as directly comparable carrier prices.

## [1.0.0] - 2026-12-24

### Added

- Local-first Python application with a responsive operations dashboard and JSON API.
- Farm, market, and transport-lane models with strict validation and atomic local JSON persistence.
- Synthetic Uttar Pradesh-focused demonstration network with transparent data disclaimers.
- Capacitated minimum-cost-flow optimizer with lane capacity, commodity, quality, transit-time, and freshness-penalty constraints.
- Network overview, commodity supply/demand comparison, farm and market administration, lane management, and shipment-plan reporting.
- Standalone C++17 minimum-cost-flow reference implementation with CMake and CTest.
- Python unit, API integration, and CLI safety tests.
- GitHub Actions CI and hardened local Docker deployment configuration.
- Setup, operation, architecture, security, configuration, and troubleshooting documentation.

### Notes

- Optimizer outputs are planning recommendations, not dispatch confirmations or live freight quotations.
- Included data is synthetic. No live commodity-price, weather, traffic, payment, or vehicle service is connected.
