# Configure26 technology baseline

Selected 28 November 2026 as the engineering baseline. **Update 29 November (frontend):** the rows for persistence, frontend, UI and map below were revised to what was built and decided; the BFF is implemented in `api/` with mock, Kafka and file-replay sources. See [FRONTEND.md](FRONTEND.md) and [FRONTEND_DEPLOYMENT_HANDOFF.md](FRONTEND_DEPLOYMENT_HANDOFF.md). Update 29 November: user logs and fetched matched-v2 output confirm one live Python/Kafka normalization and directed synthetic matching flow. Latest full image/dependency inventory, continuous simulation, live replay recovery and durable storage remain unverified. API/frontend/persistence entries below are planned choices, not implemented deliverables. Current tests use unittest; pytest/Vitest/Playwright remain baseline plans. See [TEAM_HANDOFF.md](TEAM_HANDOFF.md) and [STATUS.md](STATUS.md).

| Layer | Choice | Responsibility |
| --- | --- | --- |
| Streaming backbone | Organizer-managed Kafka and Condense custom Python deployments | Core normalization, matching, journey/pass state, segment scoring, joins, route scoring and alert decisions execute on Condense |
| Core and simulator | Python | Pure state transitions/calculations, deterministic scenario generator and validation harness |
| Kafka client | confluent-kafka | Python producers/consumers using assigned broker authentication and topic prefix; not a new Confluent Cloud account |
| Contracts/config | JSON Schema 2020-12/jsonschema implemented; Pydantic v2 and PyYAML remain optional baseline | Versioned models, explicit wire-schema validation and nullable production/proposed dev parameters |
| Geometry | pyproj implemented; Shapely remains optional baseline | Directed polyline matching/buffering using a suitable metric CRS, explicit coordinate order conversion |
| API/BFF | FastAPI and Uvicorn | Read processed outputs, materialize app views, expose REST snapshots and Server-Sent Events |
| Persistence | **None (decided 29 Nov)**: BFF keeps state in memory and rebuilds by replaying topics | PostgreSQL remains a possible later addition behind the same API; calculation stays in Condense processors |
| Frontend | React 19, TypeScript and Vite 8 (implemented) in `web/` and `mobile/` | Fleet dashboard and the driver PWA (installable web app; no native app). Hosted on Vercel; see [FRONTEND.md](FRONTEND.md) |
| UI | Plain CSS with Hallmark Furrow design tokens (`shared/design`), light only. Tailwind was not used | See [../DESIGN.md](../DESIGN.md) |
| Map | Generated SVG survey sheet, **tile-free, no map library or provider** (decided 29 Nov) | Synthetic directed road overlays, vehicles and hazards |
| Tests | pytest, Vitest, one Playwright end-to-end smoke path | Core/scenario tests, UI logic and live-view integration |
| Local packaging | uv for Python, npm for web, Docker Compose for supporting services | Reproducible locked dependencies and local API/database setup; event core still runs on Condense |

## Architectural boundary

The BFF only consumes processed decisions and serves views. It does not run RQI, route ranking, SLA inference or hazard logic outside Condense. Keep Kafka credentials on trusted services. REST is for snapshots and user selections; SSE carries server-to-browser updates with sequence IDs, reconnect and resnapshot support. Use a dedicated consumer/materializer rather than duplicating Kafka consumers in each API worker. Start with a single BFF instance and bounded fan-out; scale deliberately if needed.

## State and deployment gates

Confirm the assigned Condense template's Python version, packaging hooks, native-wheel support, multi-topic IO and outbound database connectivity before implementing the adapters. Match the Python version to that image and pin tested dependencies in uv.lock/package-lock.json; do not select prerelease libraries. Leaflet 2 beta is not the default.

PostgreSQL is the proposed durable store for the small hackathon workload, not a substitute streaming engine. Verify a reachable deployment and permissions before committing to processor checkpoint access. If Condense supplies a documented durable state facility, evaluate it for processor state while retaining PostgreSQL for app projections. Resolve the persistence adapter in the first deployed proof, not after writing the algorithm. Do not promise crash consistency merely because a database exists: define atomic state updates/output outbox and offset/replay handling, and publish outbox outputs from Condense. No external worker may take over core decision processing to bypass runtime restrictions.

Keep local dictionaries as caches only; document bootstrapping/recovery. Do not assume Condense can reach a database running on a team member's laptop. Hosting provider, credentials and network path remain deployment decisions requiring an actual connectivity test. Follow the connector budget in the build spec; do not create one connector per Python module.

## Routes, UI and simulation

Use predefined candidate routes on a synthetic connected road graph for the first demo. Shapely handles geometry, not navigation; route ranking runs on Condense using the specified ordered segments. The map renders results. Add a live navigation provider only if the team later needs unrestricted origin/destination routing. Tile service licensing/attribution and availability must be checked if a basemap is used; support a tile-free synthetic map for reproducibility.

Build driver alerts and route choice as a responsive view in the same React project initially. Native React Native packaging remains a later delivery choice, not a prerequisite for validating the pipeline. Preserve the build spec's feature priorities; this document does not remove the planned maintenance/SLA extensions.

No ML/LLM inference is required for the initial algorithm. Use explicit rules and evidence. Avoid introducing Redis, Spark, Databricks, another broker, or an independent routing microservice until a concrete requirement justifies them.

## First implementation milestone

Verify one actual Condense Python deployment with a synthetic Kafka input, schema normalization, checkpoint/replay proof, output publication and BFF visibility. Then scaffold core/simulator/contracts/API/web using the same locked runtime dependencies. Performance and compatibility remain unverified until this milestone passes.

## Primary documentation checked

- Condense Python/Java/Scala support: https://docs.zeliot.in/condense/introduction-to-condense/why-condense
- Confluent Python Kafka client: https://docs.confluent.io/kafka-clients/python/current/overview.html
- FastAPI: https://fastapi.tiangolo.com/
- Leaflet: https://leafletjs.com/
