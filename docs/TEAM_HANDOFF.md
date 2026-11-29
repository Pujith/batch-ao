# Road QI team handoff

Updated 29 November 2026 (IST). This is the starting point for teammates. AI assistants should also read [AI_CONTEXT.md](AI_CONTEXT.md). Current code baseline is `afd69ae`; exact deployed image versions need owner verification.

## Product

Road QI helps fleet operators and individual vehicle owners identify difficult road stretches, compare route costs and assess delivery deadlines using vehicle observations. The current demo uses synthetic road geometry, vehicle telemetry and proposed speed-only scoring. Repeated slowdown supports a poor-road indication; traffic, gradients, vehicle condition and real road roughness need further validation.

## Processing and hosting

| Deployment | Role | Input | Output |
| --- | --- | --- | --- |
| road-qi-simulator | simulate | Synthetic scenario plus job-decisions feedback | positions, sim-control, traffic/control copies on road-evidence-v2 |
| road-qi | normalize | positions | positions-normalized |
| road-qi-matcher | match | positions-normalized | positions-matched-scoring |
| road-qi-passes | passes | positions-matched-scoring | road-evidence-v2 |
| road-qi-scorer | rqi | road-evidence-v2 | rqi-segments |
| road-qi-decisions | decide | positions-matched-scoring and rqi-segments, bundled jobs | job-decisions |

Every topic cell above uses prefix `batch-ao_-`. The normalizer's display name has varied. `ROAD_QI_STAGE` selects behavior, scoring uses `ROAD_QI_SCORING_PROFILE=proposed-dev`, and decisions use `ROAD_QI_ROUTING_PROFILE=proposed-dev`. Keep one intended instance of each role and count every workspace deployment against organizer quotas.

Core calculations and decisions run in Condense. FastAPI on Render consumes processed scores, positions and delivery decisions and serves REST/SSE. The React dashboard and driver PWA on Vercel consume that API. The latest read-only Render check confirms Kafka connectivity, stored data and fresh incoming events. The browser's cross-origin setup and latest rerouting rollout still need a complete recorded walkthrough.

## Fourth-truck story and rollout

Three probes drive the main corridor. Once their evidence is available, TRUCK_004 departs and approaches the fork. The source consumes a fresh same-run JOB_9924 recommendation for R_B, logs `sim_route_accepted`, then emits GPS along DETOUR_1/2/3 and HW_RECOVERY. Matching confirms movement; the decision worker updates the delivery's planned route to R_B and records the route change in its reason text. A missing recommendation stops the source with a timeout; it does not create a fake turn.

The detour's quality remains unknown with insufficient supporting vehicles. A 60 km/h detour speed is an explicit synthetic source assumption. Default normal-speed probing takes roughly eight minutes; `ROAD_QI_SIM_SPEEDUP=10` gives an accelerated rehearsal using the scenario clock.

Import the updated [simulator JSON](../deploy/condense/road-qi-simulator-variables.json) in the draft before publication. Preserve the other workers' declarations when sharing an application. Publish the next unused image version. Update matcher, passes, scorer and decisions first, verify startup/replay, then start the simulator last. The matching/scoring geometry fingerprint changes and requires retained history. Follow [SIMULATOR_RUNBOOK.md](SIMULATOR_RUNBOOK.md). No additional topic is required.

## Frontend sources

- Live Kafka mode shows processed Condense results. Use **Exit demo** and select the new run/JOB_9924 for the rerouting demonstration.
- `?demo=1` requests built-in synthetic API fixtures even when the backend runs Kafka mode. It demonstrates UI features independently of the pipeline.
- `BFF_SOURCE=mock` serves fixtures by default. File replay is also supported.
- Health, maintenance, idle and hazard UI features have fixture data; their live Kafka stages remain unavailable. Delivery alerts are implemented and live.

Backend `https://road-qi-backend.onrender.com` needs `BFF_SOURCE=kafka`, processed-topic bindings and exact `BFF_CORS_ORIGINS`. `VITE_API_BASE` can override the frontend's current Render default; redeploy the frontend after a build-time URL change. Credentials stay on trusted hosts. Render Free can sleep, so check health/data before presenting.

## Read next

| File | Purpose |
| --- | --- |
| [AI_CONTEXT.md](AI_CONTEXT.md) | Concise repository handoff for the next AI assistant |
| [STATUS.md](STATUS.md) | Verified evidence and remaining rollout work |
| [SIMULATOR_RUNBOOK.md](SIMULATOR_RUNBOOK.md) | Independent source, feedback variables and visible diversion |
| [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md) | Jobs, ETA/window rules, route adoption and alerts |
| [TOPICS_AND_FRONTEND.md](TOPICS_AND_FRONTEND.md) | Exact topic names, fields and projection keys |
| [FRONTEND_DEPLOYMENT_HANDOFF.md](FRONTEND_DEPLOYMENT_HANDOFF.md) | Render/Vercel environment and verification |
| [FRONTEND.md](FRONTEND.md) | Components, API and live versus fixture capabilities |
| [CONDENSE_MAPPING.md](CONDENSE_MAPPING.md) | Runtime bindings and geometry |
| [CONNECTOR_BUDGET.md](CONNECTOR_BUDGET.md) | Six planned deployments and seven active topic names |
| [SCORING_RUNBOOK.md](SCORING_RUNBOOK.md), [STREAMING_RUNBOOK.md](STREAMING_RUNBOOK.md) | Scoring and retained-history operation; earlier incidents labelled historical |
| [CONTRACTS_AND_MATCHING.md](CONTRACTS_AND_MATCHING.md) | Schemas, geometry and matching behavior |
| [TECH_STACK.md](TECH_STACK.md), [../DESIGN.md](../DESIGN.md) | Implemented stack and visual rules |
| [AI_USAGE.md](AI_USAGE.md) | Dated AI assistance and validation |
| [CONFIGURE26_BUILD_SPEC.md](CONFIGURE26_BUILD_SPEC.md) | Accepted intended scope, including future work |

All 132 local tests passed at the rerouting baseline; Docker/latest hosted rollout remain unverified. Preserve offset-zero history, fixed layout and existing recovery guards. Later work includes real-road pilots, vibration/health/traffic evidence, durable checkpoints/projections, watermarks and production load/recovery proof.
