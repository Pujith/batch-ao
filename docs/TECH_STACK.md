# Road QI technology stack

Updated 29 November 2026 (IST). This table describes the implementation at `afd69ae`. [STATUS.md](STATUS.md) distinguishes local tests, observed live results and pending rollout.

| Layer | Implemented technology | Responsibility |
| --- | --- | --- |
| Processing platform | Condense custom Python deployments | Normalize, match, pass aggregation, RQI and delivery decisions |
| Streaming | Organizer-managed Apache Kafka; confluent-kafka | Processed event transport and simulator recommendation feedback |
| Core/source | Python | Evidence calculations, deterministic scenario signals and controlled diversion |
| Contracts | JSON Schema Draft 2020-12; jsonschema | Strict event validation and proposed development parameters |
| Geometry | pyproj; directed polylines | Metric projection, heading/continuity matching and detour GPS |
| Backend | FastAPI and Uvicorn on Render | One Kafka consumer/projection process, REST and Server-Sent Events |
| Frontend | React 19, TypeScript, Vite 8 | Fleet dashboard and driver PWA on Vercel |
| Shared UI | Plain CSS, Hallmark Furrow tokens, Red Hat fonts | Layout, formatting and visual consistency |
| Map | SVG with bundled synthetic road geometry | Road classes, vehicles and candidate route overlays |
| State | In-memory processor/read-side state plus retained-topic reconstruction | Bounded demo recovery; durable projections/checkpoints remain future work |
| Packaging/versioning | Docker, pip/uv, npm, Git/GitHub | Condense image, Python dependencies, separate frontend builds |
| Verification | unittest, broker doubles, FastAPI TestClient; frontend TypeScript/Vite build checks | 132 local tests passed at rerouting baseline |

The root image uses Python 3.12, Render was observed using 3.12.8 and local tests ran on 3.14. Runtime Python requirements are pinned in requirements.txt and api/requirements.txt; frontend versions are locked in package-lock.json files. Optional manifest extras are not evidence that a component is deployed.

## Architecture and limits

Core inference stays in Condense. The Render backend projects the processed topics for browser clients; credentials remain on trusted hosts. Each worker and the BFF use one replica/process for this demo. Durable checkpoints, outbox and a shared API projection database remain future work.

The normal frontend uses live Kafka-backed responses. `?demo=1` requests built-in synthetic fixtures; BFF_SOURCE=mock provides fixture mode independently. This distinction remains visible in the UI. The renderer uses bundled geometry and predefined routes; unrestricted navigation and external map tiles are outside the current slice.

No runtime ML/LLM inference model is needed for the proposed speed-based rules. Health, vibration and tyre evidence are future integrations. Third-party tooling and reuse disclosures are recorded in [AI_USAGE.md](AI_USAGE.md) and [../DESIGN.md](../DESIGN.md).
