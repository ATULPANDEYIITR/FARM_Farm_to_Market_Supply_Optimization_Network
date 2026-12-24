# FARM implementation plan

## Product objective

Deliver a local-first farm-to-market planning application that helps operators understand supply and demand, maintain a small logistics network, and generate cost-aware shipment recommendations. The application must be transparent about synthetic demonstration data and must not imply that its recommendations are live market quotations or confirmed dispatch orders.

## Definition of done

- [ ] A documented Python application starts from a clean checkout without third-party Python packages.
- [ ] A responsive, accessible dashboard shows network health, supply, demand, recommended shipments, and optimization outcomes.
- [ ] Farms, markets, and transport lanes have validated, persistent data models.
- [ ] A deterministic capacitated minimum-cost-flow optimizer respects supply, demand, lane capacity, quality, and transit-time constraints.
- [ ] API endpoints return consistent JSON errors, validate request size/content, and serve only known static assets.
- [ ] The default server listens on loopback; remote binding requires an explicit opt-in.
- [ ] Automated Python unit/integration tests cover validation, optimization, persistence, API behavior, and edge cases.
- [ ] The C++17 native optimizer builds with CMake and has a runnable self-test.
- [ ] CI checks Python tests/compilation, JavaScript syntax, and the C++ build/test.
- [ ] Docker configuration supports a non-root, local-only deployment with persistent application data.
- [ ] README, CHANGELOG, .env.example, .gitignore, PLAN, and PROGRESS explain setup, usage, configuration, architecture, deployment, and limitations.
- [ ] A fresh-checkout verification is performed as far as the available network/runtime allows.
- [ ] No secrets, paid-service dependencies, visibility changes, or license changes are introduced.

## Prioritized milestones

1. **Preserve and understand** — snapshot the original default-branch commit, inspect all source/configuration and record baseline findings.
2. **Core domain and optimization** — add strict domain validation, durable local storage, and a capacitated min-cost-flow engine.
3. **Operational application** — expose health, dashboard, network, mutation, reset, and optimization APIs with safe request handling.
4. **User interface** — create a responsive dashboard with overview, network, optimizer, and data-management views.
5. **Native implementation** — provide a C++17 reference optimizer with CMake and a self-test.
6. **Quality and delivery** — add automated tests, CI, Docker packaging, security guidance, complete documentation, and final verification.

## Engineering decisions

- Use the Python standard library for the server and domain layer to keep installation simple and avoid unverified third-party dependency risk.
- Use integer kilograms and integer paise-per-kilogram-equivalent cost units internally to keep optimization deterministic; display currency as INR.
- Treat all included farm, market, and lane records as synthetic demo data.
- Model recommendations as planning outputs only. The app does not book vehicles, accept payments, authenticate users, or connect to live commodity markets.
- Persist operator edits in an ignored local data directory, using atomic file replacement.
- Do not expose an unauthenticated administrative API on a public interface. Remote binding requires an explicit opt-in and remains unsuitable for internet-facing production without authentication, TLS, and deployment hardening.
- Preserve the existing project license state; do not add or change a license.
