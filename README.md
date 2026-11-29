# Batch-AO (Road QI)

**The fleet is the sensor.** Batch-AO (Road QI) infers road quality from how vehicles actually drive, then uses it to pick better routes and warn drivers in real time.

Built for **Configure 2026** (Condense x Bosch MPS) by team `batch-ao`.

![Batch-AO (Road QI) dashboard](web/public/landing/web-dashboard.png)

## For the judges

| | |
|---|---|
| Live dashboard | https://road-qi.vercel.app/ (no login; use **Exit demo** for live mode) |
| Backend health | https://road-qi-backend.onrender.com/healthz and `/api/meta` (message age in seconds) |
| Condense | Six workers, all topics prefixed `batch-ao_` (see [topic guide](docs/TOPICS_AND_FRONTEND.md)) |
| Demo walkthrough | [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) |
| AI tool disclosure | [docs/AI_USAGE.md](docs/AI_USAGE.md) |
| Licence | [MIT](LICENSE) |

## Problem

Routing picks the fastest road on the map and ignores the road surface. Bad roads cause delays, vehicle wear and cargo damage, and fleet managers only find out after a late delivery.

## Solution

Vehicles stream GPS through Condense. Batch-AO matches each position to a road segment, aggregates independent vehicle passes, and scores every segment (road quality index, confidence, support). A decision worker compares routes using that score and flags deliveries at risk. It is a closed loop: the recommended detour changes where the next truck drives, and that drive produces new evidence.

- **Manager dashboard:** road segments, route comparison, delivery alerts, live map.
- **Driver app (PWA):** plain-language warning such as "Bad road ahead".
- **No map vendor or road sensor needed.**

![Driver app](web/public/landing/driver-app.png)

## Architecture

![Batch-AO (Road QI) system architecture](docs/architecture.png)

| Component | Location | Hosting |
|---|---|---|
| Source and workers | `sim/`, `adapters/condense/`, `core/` | Condense |
| Contracts and config | `schemas/`, `config/` | Bundled with workers |
| Read-side API | `api/` | Render |
| Dashboard and driver PWA | `web/`, `mobile/`, `shared/` | Vercel |

## Demo

Three trucks drive a synthetic 4 km corridor and slow down on a poor stretch. Three independent vehicles agree, so the segment scores low with rising confidence. The routing engine recommends a detour, and a fourth truck reads that recommendation and takes it. Matching confirms the movement and the delivery job updates. Detour quality stays "unknown" until enough vehicles support it.

## Run it

```sh
python3 -m pip install '.[kafka]'
python3 -m pip install -r api/requirements.txt httpx
python3 -m unittest discover -s tests          # 132 tests at the rerouting baseline

BFF_SOURCE=mock uvicorn api.main:app --port 8000   # no Kafka needed
npm --prefix web install && npm --prefix web run dev
npm --prefix mobile install && npm --prefix mobile run dev
```

Live mode uses `BFF_SOURCE=kafka` with the bindings in [.env.example](.env.example). Never commit real credentials. Hosted simulator setup: [SIMULATOR_RUNBOOK.md](docs/SIMULATOR_RUNBOOK.md).

## Data and honesty notes

- **All data is synthetic.** Ground truth is written only for evaluation and never enters the inference topics.
- Road scores are speed-based and proposed; they need real-road validation.
- Health, idle and hazard views use built-in demo fixtures (`?demo=1`), not live telemetry.
- Not yet verified: latest hosted rerouting rollout, PWA offline mode, long-running load and recovery. The backend keeps in-memory state; durable checkpoints are future work.
- Details: [STATUS](docs/STATUS.md) and [open items](docs/OPEN_ITEMS.md).

## More documentation

[Scoring](docs/SCORING_RUNBOOK.md) · [Decisions](docs/DECISIONS_RUNBOOK.md) · [Streaming and recovery](docs/STREAMING_RUNBOOK.md) · [Frontend](docs/FRONTEND.md) · [Deployment](docs/FRONTEND_DEPLOYMENT_HANDOFF.md) · [Tech stack](docs/TECH_STACK.md) · [Build spec](docs/CONFIGURE26_BUILD_SPEC.md)
