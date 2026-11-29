# Team handoff — 29 November 2026 (IST)

**Latest increment:** pass aggregation, explicit synthetic traffic export and proposed speed-only RQI are now implemented locally with new passes/rqi roles. Start [SCORING_RUNBOOK.md](SCORING_RUNBOOK.md) for deployment and frontend contracts. The older chronological handoff below describes the pre-scoring milestone. Current runtime input was recreated as batch-ao_-positions-normalized with organizer-reported 24-hour retention; matcher input switched there. Finite 1,108-position run and live restart replay of 1,110 records with zero republished outputs are verified from supplied logs. Scoring itself is not yet live-verified.

Start here after pulling `main`. This is the teammate/AI reading guide. The accepted [build specification](CONFIGURE26_BUILD_SPEC.md) defines scope; [STATUS](STATUS.md) defines current delivery evidence. Historical entries in AI_USAGE describe their date, not necessarily current blockers. Do not assume a green deployment means correct role or end-to-end delivery.

## What we are building

Road-QI is a prototype to identify difficult road stretches from repeated localized, low-traffic vehicle slowdowns, then support road-quality and route decisions. Core processing/decisions must run in Condense; the generator produces synthetic input, and a future BFF consumes processed decisions. No road-quality score, pass aggregation, route ranking, API or frontend is implemented yet. Matching a GPS position to a road is an early stage, not the final road-quality product or a physical-damage diagnosis.

## What road-qi and road-qi-matcher mean

`road-qi` is the application/project and is also the name the user currently uses for the normalizer deployment in logs. Earlier screenshots call that deployment `road-qi-v2`. The exact current display name/image tag is not independently inventoried. `road-qi-matcher` is a separate deployed Transform. They use the same repository/image with different runtime roles; their names do not select behavior.

| Deployment/role | Entry and setting | Work performed | Does not do |
| --- | --- | --- | --- |
| road-qi / earlier road-qi-v2 | Docker starts `adapters.condense.app`; `ROAD_QI_STAGE=normalize` (default) | Validates raw position, preserves source ID/event time, stamps operational times, adds speed_mps and provenance, publishes normalized JSON | Road matching, scoring |
| road-qi-matcher | Same entrypoint; `ROAD_QI_STAGE=match` | Matches normalized positions to directed synthetic reference segments using geometry, heading and session continuity; publishes matched or explicit unmatched records | Pass/RQI/route decisions |
| Synthetic publisher | `python -m sim.publish` in development terminal | Generates paced finite/continuous positions plus separate simulation controls | Inference or a process automatically launched by deploying a worker |

A Docker command directly invoking `adapters.condense.worker` bypasses role selection. `normalizer_heartbeat` under the matcher title indicates normalization behavior; `matcher_started` and `matching_assigned` identify the matching path. Pulling source in a nested checkout does not establish the actual Condense build root. Exact live image SHA remains unverified.

## Stream bindings after history recovery

| Stage | Input | Output | Consumer group base |
| --- | --- | --- | --- |
| Normalize | batch-ao_-positions | batch-ao_-positions-normalized-v2 | batch-ao_-normalizer-v1 |
| Match | batch-ao_-positions-normalized-v2 | batch-ao_-positions-matched-v2 | batch-ao_-matcher-v1 |
| Source clock | Generator | batch-ao_-sim-control | Workers do not yet consume controls for finalization |

These are the recovery configuration advised during the session. The matched-v2 destination is screenshot-confirmed; assignment/output logs demonstrate working matching, but a full runtime environment inventory was not captured. Verify actual normalizer output equals actual matcher input before editing settings. The original normalized/matched names without `-v2` are historical; preserve them rather than deleting data. Replacement normalized/matched topics were instructed to have two partitions; latest matcher logs confirm two input/output partitions. Effective matching group observed: `batch-ao_-matcher-v1-d38f32e36c14`; do not hard-code that suffix, which is derived from configuration.

Assigned prefix is `batch-ao_`. User-reported protocol is SASL_PLAINTEXT; application mechanism spelling is `SCRAM-SHA-512`, even if the portal says SCRAM_SHA_512. Use `KAFKA_BOOTSTRAP_SERVERS` (plural), with reachable assigned endpoints, never 0.0.0.0. Optional `KAFKA_SSL_CA_LOCATION` is a mounted certificate path, not a protocol string; leave it blank for this non-TLS setup. Obtain credentials privately from the owner/Condense configuration. Never commit filled secret variables or paste credentials into AI context.

## What is actually verified

User-provided logs and the broker screenshot/full JSON establish a single live raw -> normalized -> matched -> stored Kafka output:

- Corrected raw test `ui-test-005`, run `ui-test-run-005`, key/asset `TRUCK_001`, speed 72 km/h, position 12.97/77.59, heading 90 degrees.
- Normalizer logged `position_output_confirmed`; matcher logged `matched_position_output_confirmed status=matched`.
- Matching partition 0 advanced to next_offset=1 with received=1, published=1, dropped=0; partition 1 remained idle. With consistent CRC32 and two partitions, TRUCK_001 maps to partition 0.
- Batch fetch visibly returned one `matched_position` on `batch-ao_-positions-matched-v2`, partition 0, offset 0, key TRUCK_001; source_event_ids contains ui-test-005, source_position.speed_mps=20.0.
- Match was HW_APPROACH / east / synthetic-highway-v1, distance_to_road_m=0, along_segment_m=0, local tangent about 90 degrees, match_quality=0.5. Quality is a heuristic, not a calibrated probability. GPS evidence is unknown, checks are empty, and gradient is null because altitude quality is not established.

This proves one synthetic match, not accuracy on real roads, continuous-load behavior or live restart recovery. Fixed test event time was later than operational processing time; it is not latency/clock validation. Parameters remain PROPOSED-dev-v1. Forty-seven local tests passed for implementation commit `1f7ba9c`; transport/recovery tests use broker doubles. No new application tests were run for this documentation update. Local Docker daemon access was denied.

## Failures resolved and constraints still open

- Initial single-partition guard blocked two-partition topics; pushed fix `1f7ba9c` adds independent per-partition replay/state and consistent key routing. A matcher title with normalizer heartbeats was a role/build-context warning; subsequent matching-specific logs establish corrected behavior.
- `matching_history_missing; do_not_reset_offsets_to_bypass` occurred when original normalized partition 0 began at offset 3. User reported retention 0.020833333333333332 days = 30 minutes. This supports expiry of early records; deletion events were not inspected. Increasing retention cannot restore lost records.
- Recovery used advice to provision fresh normalized/matched topic names, coordinate upstream/downstream bindings and publish a fresh run. Seven-day retention was recommended for the bounded demo if allowed; actual saved retention settings are not independently confirmed. Keep all normalized history from offset 0 and fixed partition counts; do not reset offsets to bypass missing state.
- Replay is bounded to 100,000 records per partition, requires uncompacted contiguous history and lacks durable checkpoints/outbox. Seven days only postpones history expiry; production recovery still needs implementation. At-least-once outputs can duplicate across delivery/commit crashes; consumers must dedupe/upsert stable IDs.
- Assistant's first UI sample ui-test-004 omitted required ingested_at/processed_at and was deliberately dropped. Corrected sample includes both before validation, even though normalizer replaces them. See runbook. Invalid drop commits the raw offset but does not delete the original Kafka message.
- Coordinator SASL/transport errors and one later connection reset were reported historically. Successful later output establishes working delivery at that time, not a permanent resolution of all connectivity issues. Pod-deletion popup may reflect failed-process replacement; platform events were not inspected.
- Batch fetch initially returned zero despite Size=1, then successfully returned the stored record. Cause unknown; no portal bug is established. First=Last=0 can describe one record in this UI. Live subscription was active but showed no messages; a new confirmed post-subscription publish was not established.

## Where to read and implement

| File | Purpose |
| --- | --- |
| [STATUS.md](STATUS.md) | Current live evidence, local validation and remaining work |
| [STREAMING_RUNBOOK.md](STREAMING_RUNBOOK.md) | Bindings, builds, publisher commands, valid manual test, inspection and recovery |
| [CONDENSE_MAPPING.md](CONDENSE_MAPPING.md) | Stage/input/output/state mapping |
| [CONTRACTS_AND_MATCHING.md](CONTRACTS_AND_MATCHING.md) | Schemas, fixtures, directed matching behavior and limitations |
| [OPEN_ITEMS.md](OPEN_ITEMS.md) | Remaining deployment/recovery/integration gates |
| [CONFIGURE26_BUILD_SPEC.md](CONFIGURE26_BUILD_SPEC.md) | Accepted product scope and architecture |
| [CONNECTOR_BUDGET.md](CONNECTOR_BUDGET.md) | Deployment/topic budget; separate matching uses one reserve slot |
| [AI_USAGE.md](AI_USAGE.md) | Dated AI contributions, validation and corrections |
| [../deploy/condense/README.md](../deploy/condense/README.md) | Environment declaration import; templates contain no credentials |

Code entry points: `adapters/condense/app.py`, `worker.py`, `match_worker.py`, `kafka_config.py`; pure matching in `core/matching.py`; validation in `core/contracts.py`; producer in `sim/publish.py`; formal contracts in `schemas/`; sample events in `fixtures/`; synthetic reference geometry/thresholds in `config/`; broker-double tests in `tests/test_streaming.py`.

## Resume later

Pujith deferred simulator/restart work and requested this documentation handoff. Next planned work is a finite simulator run on the actual broker, inspection of positions/control/matches, then controlled matcher restart with the same effective group and retained history. Prove committed-prefix reconstruction without republishing before extending stateful journey/pass/slowdown/RQI stages. Do not mark those checks complete based on the single test. Keep the accepted spec and existing data; verify actual bindings, retention and deployment budget before changes.

Suggested AI starting prompt: "Read docs/TEAM_HANDOFF.md, docs/STATUS.md, docs/STREAMING_RUNBOOK.md and docs/CONFIGURE26_BUILD_SPEC.md in this checkout. Explain the implemented normalizer/matcher and remaining gates before changing anything. Treat historical logs as dated evidence, preserve Kafka history/offsets, and never request or commit secrets."
