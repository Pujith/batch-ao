# Contracts and directed matching — 29 November 2026

## Implemented slice

This increment covers position input, normalized position, directed reference geometry, matched/unmatched position output, segment traffic input and simulator clock/control contracts. JSON Schema Draft 2020-12 files live in `schemas/`, with examples in `fixtures/valid` and rejection examples in `fixtures/invalid`. Pass observations, RQI, delivery jobs, route costs and alerts are also implemented schemas. Health and hazard inference remain future integrations. Matching/scoring workers now load config/reference-segments.rerouting.dev.json, which connects the original corridor to DETOUR_1/2/3 for the fourth-truck feedback demonstration.

`core.contracts.validate` enforces schemas, real UTC date-times, finite numbers, matching timestamp/event_time, speed-unit consistency and reference/traffic invariants. Unknown fields are rejected to catch drift and prevent road truth leaking into inference inputs. Optional GPS evidence and heading may be absent/null; explicitly invalid numbers are rejected. Use this validator as well as an external schema validator: JSON Schema cannot compare fields or express stateful clock monotonicity. `ClockGuard` checks sequence and scenario time per run; rewinding requires a new run ID. The new publisher emits validated controls on a separate topic; ClockGuard is still not integrated into a downstream watermark/finalization processor.

Raw and normalized positions retain `event_type=position` and are distinguished by stage-specific schema/topic, preserving the current worker contract. Normalization now validates both input and output, retaining source event ID and adding source producer/ID provenance. Match outputs use `event_type=matched_position`, a stable hash of run/asset/event-time/type, source ID, original position payload, algorithm and parameter versions. Reference/traffic envelopes are segment/direction-keyed and do not invent vehicle IDs.

The simulator now exports complete reference envelopes in `segments.jsonl`. This changes the earlier partial reference file format; regenerate old fixtures instead of feeding legacy partial reference records to the matcher. Position identity and units are preserved. Reference coordinates explicitly use latitude/longitude, EPSG:4326 and directed node/connectivity metadata. Truth remains only in the evaluation files; it never enters matching.

## Directed matching behavior

`core.matching.DirectedMatcher` projects WGS84 coordinates into a local WGS84 azimuthal equidistant metric CRS using explicit longitude/latitude conversion with `always_xy=True`. It projects onto individual polyline legs and checks heading against the tangent at the closest point, including 359/1 wraparound. It does not substitute point-to-point distance or a whole-polyline bearing. Direction is the coordinate order and graph topology; a direction label alone is not used as a compass bearing.

Geometry must be connected at declared successor endpoints, have positive legs, and agree with declared length within 2 m or 1%. All geometry and positions must fit the configured local projection radius. This prototype uses a single local area, linear candidate scans, and projected local tangents; it is not global map matching. Overlapping/near-equally plausible parallel roads or overpasses remain unmatched. Altitude cannot resolve grade separation because altitude-quality evidence is not established; gradient remains null with a reason.

Per-run/asset/trip continuity enforces forward progress within slack, unique directed reachability and an elapsed-time maximum-travel bound. At connected boundaries, the current segment is retained until successor progress exceeds the boundary margin; switches require k_switch observations. Short intermediate segments may be skipped if the directed path is unique; their coverage is explicitly unknown. Branch/path ambiguity does not manufacture coverage. Stopped/missing heading uses continuity and reduces quality; without a prior match it remains unmatched. Present GPS quality evidence is checked; absent evidence reduces quality rather than failing checks. Match quality is a heuristic evidence score, not a calibrated probability.

Input must be strictly increasing by event time within each run/asset/trip. Duplicate/late events raise before matching state changes; the Kafka adapter dedupes exact identities and logs/drops late/equal-time observations, rather than overwrite a previously matched record with an unmatched duplicate. Late revisions are not implemented. Long gaps clear continuity and produce an unmatched gap diagnostic; the next ordered observation can reacquire. `reset_run` clears run state. State and last-seen maps are in memory with no automatic eviction; callers must reset completed runs. The new Kafka adapter reconstructs this state from complete retained input independently per partition on assignment; see STREAMING_RUNBOOK.md. Basic live worker restart replay is now verified in the team handoff; broad broker/crash recovery, production checkpoints/outbox and watermark integration remain open gates.

All values in `config/matching.dev.json`, including the 20 km projection radius, are PROPOSED development fixtures, not accepted production thresholds. No real-road accuracy claim follows from synthetic tests.

## Verification of this increment

Initial core verification: 27 unittest cases passed on local Python 3.14. The subsequent streaming/two-partition increments have 47 passing tests; see STREAMING_RUNBOOK.md and STATUS.md. The offline CLI processed 1,108 synthetic positions: 1,100 matched, six switch-pending and two ambiguous diagnostics. A built wheel installed outside the checkout resolves all six schemas and the default simulator scenario. User-provided records subsequently confirmed the newer normalization/provenance behavior on Condense, but exact dependency/runtime versions were not inspected. User logs and fetched ui-test-005 matched_position output now confirm one live HW_APPROACH east match on synthetic geometry. Later finite publishing and basic matcher restart replay are verified; see TEAM_HANDOFF.md and TOPICS_AND_FRONTEND.md for current bindings and frontend guidance.

## Reproduce locally

Install the project into a Python 3.11+ virtual environment (the Condense image uses Python 3.12):

```sh
python -m pip install .
python -m unittest discover -s tests -v
python -m sim.generate --run-id matching-demo-001 --seed 42 --output-dir sim/output/matching-demo-001
python -m adapters.condense.worker --mode stdio < sim/output/matching-demo-001/positions.jsonl > sim/output/matching-demo-001/normalized.jsonl
python -m adapters.condense.match_stdio --references sim/output/matching-demo-001/segments.jsonl --config config/matching.dev.json < sim/output/matching-demo-001/normalized.jsonl > sim/output/matching-demo-001/matched.jsonl
```

Choose a new output directory for each generation. No Kafka credentials are used in this proof. Committed `fixtures/directed-short-skip.json` supplies a connected geometry/position sequence with expected outcomes, including unknown skipped coverage.

The Docker entrypoint now selects the normalization or matching role through ROAD_QI_STAGE, defaulting to normalize. Schemas are included in package and Docker context, and jsonschema/pyproj are pinned alongside the existing Kafka client. These code/dependency changes need a new Condense build/publication before runtime validation behavior changes; do not assume the already-published 0.0.2 image includes them. Directed matching now also has a locally transport-tested retained-input replay adapter, with an explicit fixed-partition-layout/history-preservation contract. Both partitions have been assigned and one match stored live; restart/reconstruction behavior remains to verify; see STREAMING_RUNBOOK.md.

Primary implementation references: https://pyproj4.github.io/pyproj/stable/api/transformer.html and https://python-jsonschema.readthedocs.io/en/stable/validate/ .

## Latest verification

All 132 tests passed at rerouting baseline afd69ae, including a complete offline feedback chain from raw positions through matching, pass aggregation, road scores, recommendations and actual detour movement. The original three-truck fixture remains available for historical regression. Geometry changes alter matcher/scorer recovery fingerprints; retain the required history and verify new assignments on rollout. See [SIMULATOR_RUNBOOK.md](SIMULATOR_RUNBOOK.md).
