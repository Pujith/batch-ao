# Road QI

Real-time road and route insights for fleet operators and individual vehicle owners, built for Configure26. Synthetic vehicle observations flow through Condense to road-quality indications, route comparisons and delivery alerts, then through a Render FastAPI backend to the Vercel dashboard and driver PWA.

Start with [team handoff](docs/TEAM_HANDOFF.md), [AI context](docs/AI_CONTEXT.md) and [status](docs/STATUS.md). Current rerouting baseline is `afd69ae`; latest Condense image rollout remains to be verified.

## Demo flow

Three trucks traverse a synthetic 4 km corridor and provide independent slowdown evidence. TRUCK_004 departs afterward. Its source reads a real route recommendation from the decision worker, then generates positions on the recommended detour. Matching confirms the movement and delivery tracking updates the selected route. Detour quality remains unknown while support is insufficient.

Deploy the continuous source with [SIMULATOR_RUNBOOK.md](docs/SIMULATOR_RUNBOOK.md), using the [populated source JSON](deploy/condense/road-qi-simulator-variables.json). The source runs independently of the Condense IDE. Update matcher, passes, scorer and decisions before starting the latest simulator image. Existing output topics are reused.

## Components

| Component | Location | Hosting |
| --- | --- | --- |
| Source and normalization/matching/pass/scoring/decision workers | sim/, adapters/condense/, core/ | Condense |
| Contracts and scenario/configuration | schemas/, config/, sim/scenarios/ | Bundled with workers |
| FastAPI read-side backend | api/ | Render |
| Manager dashboard and driver PWA | web/, mobile/, shared/ | Vercel |

The backend consumes rqi-segments for roads, positions-matched-scoring for vehicles and job-decisions for delivery/route/alert views. Every Kafka name uses the assigned batch-ao_- prefix. [Topic and frontend guide](docs/TOPICS_AND_FRONTEND.md) records the exact names, fields, current bindings and older test topics.

## Local commands

Use an isolated Python environment from the repository root.

```sh
python3 -m pip install '.[kafka]'
python3 -m pip install -r api/requirements.txt httpx
python3 -m unittest discover -s tests
```

Offline three-truck fixture generation writes to a new output directory.

```sh
python3 -m sim.generate --run-id highway-demo-001 --seed 42 --output-dir sim/output/highway-demo-001
```

Outputs are positions.jsonl, segments.jsonl, evaluation-only ground_truth.jsonl and manifest.json. Ground truth never enters the inference topics.

For a terminal publisher, configure the assigned Kafka connection/authentication, raw/control/evidence topics and run `python -m sim.publish --cycles 1 --speedup 10`. The hosted source additionally reads job-decisions for controlled diversion; see its runbook for all variables. CLI default fixtures remain three-truck inputs; the hosted simulate role selects the four-truck feedback scenario.

```sh
BFF_SOURCE=mock uvicorn api.main:app --host 0.0.0.0 --port 8000
npm --prefix web install
npm --prefix web run dev
npm --prefix mobile install
npm --prefix mobile run dev
```

For live backend mode use BFF_SOURCE=kafka and the processed-topic bindings in [.env.example](.env.example). Keep secrets in ignored local files or host environment settings. Render uses one Uvicorn worker. The API can run without web/dist; the frontend build is hosted separately.

The frontend's normal view uses the configured backend. Its Try demo / ?demo=1 mode requests built-in synthetic fixtures. Use Exit demo for the live Condense demonstration. Health/maintenance/idle/hazard UI fixtures do not establish live telemetry processing.

## Verification and limits

132 local tests passed at the rerouting baseline. Live evidence confirms the earlier normalization/matching/pass/RQI/decision chain and Render Kafka ingestion. Docker/latest hosted rerouting, PWA offline behavior and long-running load/recovery remain to be verified. Proposed speed-only scores and cost parameters need real-road validation.

Matching/scoring reconstruction requires complete retained offset-zero history and fixed partition layout, with a 100000-record input budget per partition. The backend keeps in-memory projections. Durable checkpoints/outbox, full watermarks/late corrections and real health/vibration integrations remain future work.

## Documentation

- [Simulator](docs/SIMULATOR_RUNBOOK.md), [delivery decisions](docs/DECISIONS_RUNBOOK.md), [scoring](docs/SCORING_RUNBOOK.md) and [streaming/recovery](docs/STREAMING_RUNBOOK.md).
- [Frontend architecture](docs/FRONTEND.md), [Render/Vercel deployment](docs/FRONTEND_DEPLOYMENT_HANDOFF.md) and [design](DESIGN.md).
- [Condense mapping](docs/CONDENSE_MAPPING.md), [budgets](docs/CONNECTOR_BUDGET.md), [contracts/matching](docs/CONTRACTS_AND_MATCHING.md) and [technology stack](docs/TECH_STACK.md).
- [Open items](docs/OPEN_ITEMS.md), [AI usage](docs/AI_USAGE.md) and [accepted build specification](docs/CONFIGURE26_BUILD_SPEC.md).

All scenario data is synthetic. Existing samples under data/ are reference material. Dependency, template and AI assistance disclosures are recorded in the project documentation.
