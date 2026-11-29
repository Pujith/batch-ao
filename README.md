# Configure26 — road evidence prototype

Implementation base: [build specification](docs/CONFIGURE26_BUILD_SPEC.md).
Technology decisions: [TECH_STACK.md](docs/TECH_STACK.md).
Teammates and AI assistants: start with [TEAM_HANDOFF.md](docs/TEAM_HANDOFF.md) for deployment roles, verified output, troubleshooting and the reading order.

**Phase 2 route cost and delivery SLA stage:** [DECISIONS_RUNBOOK.md](docs/DECISIONS_RUNBOOK.md) (implemented and tested offline, not yet deployed).

**Frontend deployment handoff (Vercel):** [FRONTEND_DEPLOYMENT_HANDOFF.md](docs/FRONTEND_DEPLOYMENT_HANDOFF.md); structure and components: [FRONTEND.md](docs/FRONTEND.md); design: [DESIGN.md](DESIGN.md).

**Frontend topic/data guide:** [TOPICS_AND_FRONTEND.md](docs/TOPICS_AND_FRONTEND.md). Use rqi-segments for scores and positions-matched-scoring for vehicle markers through a backend consumer.

New scoring stage and frontend contract: [SCORING_RUNBOOK.md](docs/SCORING_RUNBOOK.md).

Current delivery status and work split: [STATUS.md](docs/STATUS.md).
Continuous publisher and matching deployment: [STREAMING_RUNBOOK.md](docs/STREAMING_RUNBOOK.md).

## First working increment

A Python dry-run simulator produces position events for three synthetic trucks. Each travels a one-kilometre approach, a two-kilometre slow stretch, and a one-kilometre recovery stretch. Scenario values are labelled **PROPOSED (not validated)** development fixtures, not ratified algorithm thresholds. Travel distance follows speed and elapsed scenario time; reference geometry contains no quality labels.

From this repository, with Python 3.11 or newer and a virtual environment:

```sh
python3 -m pip install .
python3 -m unittest discover -s tests -v
python3 -m sim.generate --run-id highway-demo-001 --seed 42 --output-dir sim/output/highway-demo-001
```

The output directory must be new. The command writes:

| File | Consumer |
| --- | --- |
| `positions.jsonl` | Future position ingress; coordinates/speed only, no segment assignment or road-quality answer |
| `segments.jsonl` | Reference geometry; directed synthetic segments without truth |
| `ground_truth.jsonl` | Evaluation only; never feed into road inference |
| `manifest.json` | Reproduction metadata including the private synthetic scenario; evaluation only |

The same scenario, seed and run ID reproduce vehicle signals/event IDs. Operational emission timestamps intentionally reflect the actual generation time; changing run ID changes event identity. The iterator produces events in global event-time order. This command is an offline dry run, not a real-time publisher and not the final hackathon pipeline.

## Status and next steps

Implemented: deterministic scenario generation, formal schemas for position/normalized position/reference/matched position/traffic/clock events, typed validation, directed polyline matching with continuity/hysteresis, metric-distance geometry, isolated truth and correctness tests. See [CONTRACTS_AND_MATCHING.md](docs/CONTRACTS_AND_MATCHING.md) for contracts, fixtures, runnable offline matching and limitations.

Implemented next: proposed demo pass/RQI contracts, pass aggregation, explicit synthetic traffic export and cross-vehicle speed-only RQI in new passes/rqi Condense roles. See the scoring runbook for configuration and declared limits. Since then added: route-cost and delivery-SLA stage (`decide`, tested offline, not deployed; see the decisions runbook), a BFF and two apps (`web/`, `mobile/`). Still pending: hazard, health and idle contracts and stages, full confounder/watermark/revision logic, durable checkpoints/outbox. The new Kafka matching role reconstructs state from complete retained input independently per partition before processing new records. It requires ordered per-session events and stops on history loss or its 100,000-record per-partition budget. Finite 1108-position live flow, basic matcher restart replay, pass generation and poor/good/unknown scoring logs are now verified. Continuous/load/crash coverage beyond those checks remains unverified; the BFF read of live output was observed once. Thresholds in config/matching.dev.json are proposed fixtures, not validated production values. Simulator acceleration/braking dynamics and realistic GPS noise remain future refinements.

jsonschema 4.25.1 and pyproj 3.7.2 are pinned for this increment; full transitive lockfiles and Condense compatibility of the new dependencies remain to verify. The simulator's segments.jsonl now contains formal reference envelopes; regenerate earlier partial-reference exports.

## Condense integration

### Normalization worker (second increment)

Root `Dockerfile` starts `python -m adapters.condense.app` using Python 3.12 and pinned dependencies in `requirements.txt`; schemas and truth-free matching configuration are included in the image context. ROAD_QI_STAGE defaults to normalize; match selects the separate normalized-to-matched Kafka role. The new contracts/dependencies require a fresh Condense build/publication. Build context must be the repository root. This is a normal Kafka worker container. User-supplied screenshots show road-qi-v2 version 0.0.2 Running; user-pasted output confirms live normalization, speed conversion and new source-provenance fields. The missing-Dockerfile blocker is resolved, but the exact remote folder correction was not independently verified. Later user logs and broker output also verify directed matching for ui-test-005 on the matched-v2 topic. Later logs verify finite publishing and basic restart replay as well as pass/scoring outputs; see the current topic guide and handoff for exact bindings and evidence.

The worker validates our existing position envelope, preserves source identity/event time, stamps receipt/processing times and adds `payload.speed_mps`. It does not compute road scores yet. In addition to authentication variables in `.env.example`, configure **our worker's** variables below through Condense's environment panel; these are not claimed platform-provided names:

| Variable | Meaning |
| --- | --- |
| `KAFKA_BOOTSTRAP_SERVERS` | Organizer-supplied broker endpoints |
| `KAFKA_SECURITY_PROTOCOL` | Supplied protocol, selected explicitly |
| `KAFKA_TOPIC_PREFIX` | Exact assigned resource prefix, including delimiter if assigned |
| `KAFKA_INPUT_TOPIC` | Existing prefixed raw-position topic |
| `KAFKA_OUTPUT_TOPIC` | Different existing prefixed normalized-position topic |
| `KAFKA_CONSUMER_GROUP` | Prefixed group dedicated to this worker |
| `KAFKA_SASL_MECHANISM`, `KAFKA_SASL_USERNAME`, `KAFKA_SASL_PASSWORD` | Required for SASL, taken from organizer configuration |
| `KAFKA_SSL_CA_LOCATION` | Optional mounted CA certificate path |

Pre-create only approved topics within the assigned limits; do not guess the prefix from the workspace name. Live normalization broker access and environment mapping are confirmed by user-supplied output. Matching delivery is confirmed for one test; continuous publisher access and certificate variants remain to verify. Never commit values. The worker does not automatically load `.env` files.

Offline transformation check (after installing project dependencies):

```sh
python3 -m adapters.condense.worker --mode stdio < sim/output/highway-demo-001/positions.jsonl > sim/output/highway-demo-001/normalized.jsonl
```

Kafka mode uses explicit input-offset commits after confirmed output delivery. Invalid records are logged by category without payloads and deliberately dropped/committed. Unconfirmed output fails the process without committing that input, allowing replay on restart. A crash between delivery and offset commit can duplicate output; the event ID is preserved for downstream deduplication. Producer idempotence does not provide end-to-end exactly-once semantics. The Kafka client handles reconnect/retry; sustained delivery failure requires the deployment supervisor/operator to restart the failed process. No stateful recovery claim is made for this stateless normalization spike.

The `road-qi` custom Transform has been built and published. Import [road-qi-variables.json](deploy/condense/road-qi-variables.json) in the application editor through Add Variables > Upload JSON, then inspect/save the declarations and supply assigned runtime values privately. See the [import guide](deploy/condense/README.md) and [remaining platform gates](docs/OPEN_ITEMS.md). The template is based on Condense’s downloaded sample; the user confirmed live import, normalization and later matching output. Existing working deployments need no rebuild for this documentation refresh.

Core processing and decisions will run in Condense. The local dry run is only for data generation/testing; the BFF in `api/` only consumes processed output. Follow the connector budget in the build specification.

## Configuration and credentials

`.env.example` lists the connection-variable names; set values only in a local ignored environment file or the Condense secret/environment panel. No credentials are required for the current dry run. The Kafka prefix must be the assigned value, not inferred from the workspace display name.

All generated data is synthetic. Existing simulator samples in `data/` are reference material. AI assistance and validation are recorded in [AI_USAGE.md](docs/AI_USAGE.md).

## Continuous publishing and matching

`python -m sim.publish --cycles 0 --speedup 1` publishes continuously after installing `.[kafka]` and configuring the assigned connection, raw topic and KAFKA_CONTROL_TOPIC in that terminal. It prompts for a missing SASL password. Use `--cycles 1 --speedup 10` for a finite first test. Run/cycle IDs are unique; retries preserve event IDs and signals use scenario time. Ground truth is never published to inference topics.

Deploy a separate instance of the same image with ROAD_QI_STAGE=match, normalized input, matched output and a separate group base. The matcher appends a configuration fingerprint to the group and reconstructs retained input from offset 0 on assignment. A fixed partition layout, consistent CRC32 asset keys, immutable full input history and ordered per-vehicle events are explicit prototype limits. Keep one replica for the first live verification. It does not calculate RQI. See [STREAMING_RUNBOOK.md](docs/STREAMING_RUNBOOK.md) for the four-topic plan, import templates, exact setup/inspection commands and recovery tests.

## Web dashboard, driver PWA and mock API (Phase 1)

`web/` (fleet manager), `mobile/` (driver PWA) and `api/` (mock BFF) are separate from the Condense image; the root `.dockerignore` allow-list keeps them out of the build context. Design system: [DESIGN.md](DESIGN.md) (Hallmark, Furrow theme). The API serves synthetic fixtures labelled `source: "mock"` until the real pipeline outputs are wired.

```sh
uv run --no-project --python 3.12 --with-requirements api/requirements.txt uvicorn api.main:app --port 8000
npm --prefix web install && npm --prefix web run dev      # http://localhost:5173
npm --prefix mobile install && npm --prefix mobile run dev # http://localhost:5174/?vehicle=TRUCK_001
```

### BFF data sources (mock, Kafka, file replay)

`BFF_SOURCE=mock` (default) serves fixtures. `BFF_SOURCE=kafka` makes `api/kafka_source.py` consume the processed outputs `rqi_segment` and `matched_position` (read-only; explicit partition assignment, no offset commits, bounded replay of the position topic, reconnect with backoff) and join them with the bundled truth-free road map. It never computes scores; there is no hazard or alert stage yet, so those are reported as unavailable (`capabilities` in `meta`) rather than derived. Freshness is evaluated against payload `expires_at` on the scenario clock, so an expired score shows as stale/unknown, never fresh.

Set the BFF-specific values in the API process environment (the names are also listed in the Kafka-backed API section of `.env.example`; secrets must never be committed or sent to the browser): `KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_SECURITY_PROTOCOL`, `KAFKA_SASL_MECHANISM`, `KAFKA_SASL_USERNAME`, `KAFKA_SASL_PASSWORD` (SASL only), `KAFKA_TOPIC_PREFIX`, `KAFKA_RQI_TOPIC` (for example `batch-ao_-rqi-segments`), `KAFKA_MATCHED_TOPIC` (for example `batch-ao_-positions-matched-scoring`) and `KAFKA_CONSUMER_GROUP` (a dedicated, prefixed group for the BFF). `KAFKA_DECISIONS_TOPIC` is optional and enables route/job/alert data when the decide stage is deployed. Topic names must start with the assigned prefix. This reader keeps its projection in process memory and needs an always-on API host; Vercel serverless functions are not suitable for Kafka mode.

```sh
BFF_SOURCE=kafka uv run --no-project --python 3.12 \
  --with-requirements requirements.txt --with-requirements api/requirements.txt \
  uvicorn api.main:app --port 8000
```

`GET /healthz` reports `kafka_connected`; `meta.kafka` in every response has message age and applied/dropped counts. To check the API and UI offline against real pipeline output without a broker, set `BFF_REPLAY_FILE` to a JSONL capture of `rqi_segment` and `matched_position` events (source shows as file replay). Not yet verified against the live broker.
