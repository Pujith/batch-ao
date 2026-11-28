# Configure26 — road evidence prototype

Implementation base: [build specification](docs/CONFIGURE26_BUILD_SPEC.md).
Technology decisions: [TECH_STACK.md](docs/TECH_STACK.md).

## First working increment

A dependency-free Python dry-run simulator produces position events for three synthetic trucks. Each travels a one-kilometre approach, a two-kilometre slow stretch, and a one-kilometre recovery stretch. Scenario values are labelled **PROPOSED (not validated)** development fixtures, not ratified algorithm thresholds. Travel distance follows speed and elapsed scenario time; reference geometry contains no quality labels.

From this repository, with Python 3.11 or newer:

```sh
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

Implemented: initial position envelope checks, deterministic scenario generation, metric-distance geometry, isolated ground truth, and unit checks for ordering, identity, physics and invalid data.

Not implemented yet: full Pydantic/JSON Schema contracts for all streams, traffic feed, clock control, Kafka publishing/retries, processing/road scores, checkpoint recovery, route ranking, API or UI. The reference/truth files are initial fixture field views, not the completed stream envelopes required by section 7.12. Do not publish them unchanged as final wire contracts. The simulator is deliberately abrupt at segment boundaries; acceleration/braking dynamics and realistic GPS noise are later scenario refinements.

The first position checks use only the standard library so they run before platform dependencies are available. Optional dependencies are declared in `pyproject.toml` but are not installed or locked yet; verify the Condense Python image and packages before generating the lockfile.

## Condense integration

Use Applications to inspect/create a custom Transform development application. Capture the starter entrypoint, dependency file, Dockerfile, environment-variable names, topic bindings and supported runtime. Do not share credential values. See [OPEN_ITEMS.md](docs/OPEN_ITEMS.md).

Core processing and decisions will run in Condense. The local dry run is only for data generation/testing; the BFF will only consume processed decisions. Follow the connector budget in the build specification.

## Configuration and credentials

`.env.example` lists the connection-variable names; set values only in a local ignored environment file or the Condense secret/environment panel. No credentials are required for the current dry run. The Kafka prefix must be the assigned value, not inferred from the workspace display name.

All generated data is synthetic. Existing simulator samples in `data/` are reference material. AI assistance and validation are recorded in [AI_USAGE.md](docs/AI_USAGE.md).
