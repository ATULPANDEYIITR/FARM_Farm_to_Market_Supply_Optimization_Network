# Changelog

All notable project changes are recorded here.

## [1.1.0] - 2026-12-24

### Added

- Scenario sensitivity analysis across multiple freshness-penalty assumptions using one consistent network snapshot, demonstrated by an alternate faster tomato corridor.
- Route eligibility diagnostics identifying disabled lanes, zero capacity, commodity mismatches, quality failures, transit violations, and unavailable supply or demand.
- Market feasibility explanations, commodity-level cost summaries, and optimizer objective transparency.
- Full update/delete lifecycle for farms, markets, and transport lanes with referential-integrity protection.
- Responsive record editor, delete confirmations, scenario comparison table, and recent activity timeline.
- Append-only local JSONL audit history for successful create, update, delete, and reset operations.
- Spreadsheet-safe shipment-plan CSV export, including lane, farm, market, quantity, transit, and cost fields.
- Automated tests for scenarios, route explanations, record lifecycle, and audit history.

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
