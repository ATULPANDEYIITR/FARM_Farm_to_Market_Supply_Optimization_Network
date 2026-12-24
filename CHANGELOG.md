# Changelog

All notable project changes are recorded here.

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
