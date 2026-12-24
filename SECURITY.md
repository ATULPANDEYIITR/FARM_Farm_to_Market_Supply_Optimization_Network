# Security policy

## Supported deployment boundary

FARM is a local-first planning application. The Python server binds to 127.0.0.1 by default. It has no user authentication, authorization, TLS termination, or multi-tenant isolation. Do not expose it directly to the public internet or an untrusted network.

For trusted private deployment, place the service behind an authenticated reverse proxy, terminate TLS at that proxy, restrict access at the network layer, and review data-retention and backup policy. Setting FARM_ALLOW_REMOTE=1 only permits a non-loopback bind; it does not add authentication or make the application internet-safe.

## Built-in safeguards

- JSON request bodies are limited to 256 KB and must use application/json.
- Domain values, identifiers, references, integer quantities, and numeric costs are validated before persistence or optimization.
- Browser-originated state changes are restricted to the same origin.
- Static serving is restricted to a fixed allowlist; arbitrary filesystem paths are not exposed.
- Response headers include a restrictive Content Security Policy, frame denial, MIME sniffing protection, and same-origin resource policy.
- Local data writes use a temporary file and atomic replacement.
- Docker runs as a non-root user, drops Linux capabilities, uses a read-only root filesystem, and binds the published port to loopback.

## Data considerations

The included dataset is synthetic. Do not enter personal, commercially confidential, or regulated data until an appropriate access-control, encryption, backup, and retention model has been deployed.

## Reporting

Report suspected vulnerabilities privately to the repository owner. Include the affected version, impact, and a reproducible description. Do not publish credentials, personal data, or exploit payloads in an issue.


## Audit history

Successful record creation, update, deletion, and demo reset operations are recorded in \`var/audit.jsonl\` (or alongside the configured FARM_DATA_FILE). The audit file is created with owner-only permissions on supported POSIX filesystems. Events contain a generated event ID, UTC timestamp, a generic local-operator label, action, resource type, and record ID; full farm, market, and lane payloads are not duplicated into the log.

The audit log is local operational history, not a cryptographically tamper-evident ledger. Protect it with the same filesystem permissions, backup controls, and retention policy as the network data. The audit endpoint is read-only and is subject to the same local-only deployment boundary as the rest of the API.


## CSV export safety

The shipment-plan CSV exporter prefixes text cells that begin with spreadsheet formula characters with an apostrophe. This reduces formula-injection risk when a farm or market name is opened in spreadsheet software. Exported CSV files remain operator-controlled data and should be handled under the same confidentiality rules as the local network workspace.


## Version-2 planning data

Inventory lots include harvest timestamps, quantities, shelf-life assumptions, quality-decay rates, storage requirements and procurement-cost assumptions. Vehicle records include payload, distance, transit, refrigeration, trip availability and operating costs. Market records may include expected sale prices.

These values are operational inputs, not verified third-party data. The local planning API is unauthenticated and must remain behind the same loopback-only boundary unless an authenticated access layer is deployed. Treat inventory, vehicle and margin data as commercially sensitive. Back up the v2 JSON workspace and audit file together.

The demand forecast is a baseline method and does not validate its assumptions against live market signals. The fleet allocation step is heuristic. Do not use the output as a dispatch instruction without human review and operational checks.


Financial projections are suppressed whenever planned shipment volume cannot be fully covered by the configured fleet. This avoids presenting a cash-margin estimate for an incomplete vehicle assignment. Freshness and expiry-pressure values are decision scores only; they are not accounting entries or payable freight charges.


## Cold-chain capability

Fleet storage capability is modeled as one of ambient, chilled, or frozen. Legacy refrigerated=true records are normalized to chilled; they are not assumed to support frozen transport. A frozen lot can only be assigned to a vehicle explicitly marked frozen. Operators must verify actual vehicle equipment, temperature logging, handling procedures, and regulatory compliance outside this planning model.
