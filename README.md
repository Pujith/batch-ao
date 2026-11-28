# Configure26 — road evidence prototype

Implementation base: [build specification](docs/CONFIGURE26_BUILD_SPEC.md).
Technology decisions: [TECH_STACK.md](docs/TECH_STACK.md).
Current delivery status and work split: [STATUS.md](docs/STATUS.md).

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

Not implemented yet: the remaining health/pass/RQI/hazard/route/job wire contracts, simulator traffic/control publishing, Kafka position publishing/pacing/retries, stateful scoring, durable replay/checkpoint integration, route ranking, API or UI. The matcher requires ordered per-session input and its state is in memory; it is not yet connected to the Kafka entrypoint. Thresholds in config/matching.dev.json are proposed fixtures, not validated production values. Simulator acceleration/braking dynamics and realistic GPS noise remain future refinements.

jsonschema 4.25.1 and pyproj 3.7.2 are pinned for this increment; full transitive lockfiles and Condense compatibility of the new dependencies remain to verify. The simulator's segments.jsonl now contains formal reference envelopes; regenerate earlier partial-reference exports.

## Condense integration

### Normalization worker (second increment)

Root `Dockerfile` starts `python -m adapters.condense.worker` using Python 3.12 and pinned dependencies in `requirements.txt`; schemas are included in the image context. The new contracts/dependencies require a fresh Condense build/publication. Build context must be the repository root. This is a normal Kafka worker container. User-supplied Condense screenshots show version `0.0.1` as Transform, Published and Build Complete; a later deployment screenshot shows Error. The missing-Dockerfile blocker is resolved, but the exact remote folder correction was not independently verified. Live Kafka input/output and runtime health remain unverified.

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

Pre-create only approved topics within the assigned limits; do not guess the prefix from the workspace name. Broker reachability, authentication, certificates and deployment environment names are not yet tested. Never commit values. The worker does not automatically load `.env` files.

Offline transformation check (after installing project dependencies):

```sh
python3 -m adapters.condense.worker --mode stdio < sim/output/highway-demo-001/positions.jsonl > sim/output/highway-demo-001/normalized.jsonl
```

Kafka mode uses explicit input-offset commits after confirmed output delivery. Invalid records are logged by category without payloads and deliberately dropped/committed. Unconfirmed output fails the process without committing that input, allowing replay on restart. A crash between delivery and offset commit can duplicate output; the event ID is preserved for downstream deduplication. Producer idempotence does not provide end-to-end exactly-once semantics. The Kafka client handles reconnect/retry; sustained delivery failure requires the deployment supervisor/operator to restart the failed process. No stateful recovery claim is made for this stateless normalization spike.

The `road-qi` custom Transform has been built and published. Import [road-qi-variables.json](deploy/condense/road-qi-variables.json) in the application editor through Add Variables > Upload JSON, then inspect/save the declarations and supply assigned runtime values privately. See the [import guide](deploy/condense/README.md) and [remaining platform gates](docs/OPEN_ITEMS.md). The template is based on Condense’s downloaded sample; successful live import remains unverified.

Core processing and decisions will run in Condense. The local dry run is only for data generation/testing; the BFF will only consume processed decisions. Follow the connector budget in the build specification.

## Configuration and credentials

`.env.example` lists the connection-variable names; set values only in a local ignored environment file or the Condense secret/environment panel. No credentials are required for the current dry run. The Kafka prefix must be the assigned value, not inferred from the workspace display name.

All generated data is synthetic. Existing simulator samples in `data/` are reference material. AI assistance and validation are recorded in [AI_USAGE.md](docs/AI_USAGE.md).
