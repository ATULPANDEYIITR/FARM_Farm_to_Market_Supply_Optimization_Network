# FARM implementation plan

## Product objective

Deliver a local-first farm-to-market planning application that helps operators understand supply and demand, maintain a small logistics network, and generate cost-aware shipment recommendations. Synthetic demonstration data and planning-only outputs are clearly identified.

## Definition of done

- [x] Documented Python application starts without third-party Python packages.
- [x] Responsive dashboard shows network health, supply, demand, recommended shipments, and optimization outcomes.
- [x] Advanced Planning workspace supports forecasts, inventory lots, fleet records, and perishable plan review.
- [x] Farms, markets, transport lanes, inventory lots, and fleet vehicles have validated, persistent data models.
- [x] Version-1 network data migrates to the version-2 schema without losing farm, market, or lane records.
- [x] Deterministic capacitated minimum-cost-flow optimizer respects supply, demand, lane capacity, quality, and transit-time constraints.
- [x] Perishable lot allocation enforces harvest age, shelf life, and estimated arrival quality.
- [x] Fleet planning assigns vehicle trips under payload, distance, transit, refrigeration, and trip-availability limits and reports market-level shortfalls.
- [x] Financial margin is withheld when vehicle assignments cannot cover the complete plan.
- [x] A transparent demand baseline and indicative margin projection are available with model caveats.
- [x] API validates request sizes and content, returns JSON errors, and serves only allowlisted static assets.
- [x] Server listens on loopback by default; remote binding requires explicit opt-in.
- [x] Python tests cover validation, optimization, persistence, API behavior, and edge cases.
- [x] C++17 reference optimizer builds with CMake and a CTest self-test.
- [x] Hosted CI is green for Python 3.11, Python 3.13, JavaScript syntax, C++17 build/self-test, and Docker image build (run 51506178679).
- [x] Docker uses a non-root user, read-only root filesystem, loopback-only host publishing, and persistent data.
- [x] README, CHANGELOG, .env.example, .gitignore, PLAN, PROGRESS, and SECURITY document usage and deployment boundaries.
- [x] Clean independent source-copy verification follows documented setup/build/test commands.
- [x] No secrets, paid-service dependencies, visibility changes, or license changes introduced.
- [x] Scenario sensitivity analysis compares multiple freshness assumptions against one network snapshot and demonstrates route changes.
- [x] Optimizer explains lane eligibility, market shortfalls, and commodity-level cost contribution.
- [x] Farms, markets, and lanes support validated updates and reference-safe deletion.
- [x] Successful network mutations produce local audit events and API reads expose recent activity.

## Prioritized milestones

1. **Preserve and understand** — completed. Original files and repository metadata inspected; original main head preserved on backup-before-agent.
2. **Core domain and optimization** — completed. Validation, atomic local storage, and capacitated min-cost-flow engine implemented.
3. **Operational application** — completed. Health, dashboard, network, record creation, reset, and optimization APIs implemented with request safeguards.
4. **User interface** — completed. Responsive overview, network, optimizer, and data-management views implemented.
5. **Native implementation** — completed. C++17 reference solver, CMake build, and CTest self-test implemented.
6. **Quality and delivery** — completed. Tests, CI workflow, Docker packaging, operating/security documentation and hosted checks are complete.
7. **Advanced planning operations** — completed in 1.1.0. Scenario comparisons, route eligibility explanations, market feasibility diagnostics, record update/delete lifecycle, and local audit history.
8. **FARM 2.0** — completed and CI-verified. Schema v2, harvest lots, shelf-life-aware allocation, ambient/chilled/frozen fleet feasibility, demand baseline, indicative margin safeguards, CLI workflow and Advanced Planning workspace.

## Engineering decisions

- Use the Python standard library to avoid third-party dependency risk.
- Use integer kilograms and paise-scaled cost units internally for deterministic optimization; display costs as INR.
- Treat included farm, market, and lane records as synthetic demo data.
- Recommendations are planning outputs only. The app does not book vehicles, accept payments, authenticate users, or connect to live commodity markets.
- Persist operator edits in an ignored local data directory using atomic file replacement.
- Do not expose an unauthenticated API on a public interface. Remote binding requires explicit opt-in and remains unsuitable for internet-facing production without authentication, TLS, and deployment hardening.
- Preserve existing license state; no license file or license change was introduced.

- [x] Clean-checkout CI workflow covers both Python versions, frontend syntax, C++17 tests, and Docker image build.

## Verification limitations

- A fresh remote Git clone was blocked in the earlier execution environment. GitHub Actions is the authoritative clean-checkout build/test path for this development round.
- Docker is not installed locally. The image is configured and a CI image-build job is provided, but a local image build was unavailable.
- The GitHub write integration does not expose tag creation. The original commit is preserved on a backup branch; no tag is claimed.
- No hosting target or deployment credentials were configured. Docker Compose is provided for local deployment; no public deployment was attempted.
