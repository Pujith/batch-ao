# Continuous simulation and Kafka matching

Current operation is documented in [TEAM_HANDOFF.md](TEAM_HANDOFF.md), [STATUS.md](STATUS.md) and [SIMULATOR_RUNBOOK.md](SIMULATOR_RUNBOOK.md). The hosted source now supports four-truck recommendation feedback, matcher/scorers load the extended detour reference, delivery decisions have live evidence, and the backend runs on Render. The earlier deployment increments and recovery incidents below remain dated operational history. For the new rollout update matcher, passes, scorer and decisions before starting the source.

Updated 29 November 2026 (IST). A finite 1,108-position normalization/matching run and matcher restart replay without republishing are verified from supplied logs. Later pass/RQI outputs are live-confirmed too. Current frontend/topic reference: [TOPICS_AND_FRONTEND.md](TOPICS_AND_FRONTEND.md). Continuous/load/crash cases beyond the verified finite run remain open. Start with [TEAM_HANDOFF.md](TEAM_HANDOFF.md) for role explanations and evidence.

## Deployments and topics

Keep normalization and matching as two deployments of the same image, each with one replica. This splits the build spec’s combined normalize/match slot and therefore uses one reserve deployment slot. Verify the actual workspace total stays <=10 before deployment; see CONNECTOR_BUDGET.md. Current scoring adds road-qi-passes and road-qi-scorer; see SCORING_RUNBOOK.md. Alerts remain unimplemented.

| Setting | Normalizer (new road-qi deployment) | Matcher (road-qi-matcher) |
| --- | --- | --- |
| ROAD_QI_STAGE | normalize (default for backward compatibility) | match |
| KAFKA_INPUT_TOPIC | batch-ao_-positions | batch-ao_-positions-normalized |
| KAFKA_OUTPUT_TOPIC | batch-ao_-positions-normalized | batch-ao_-positions-matched-scoring |
| KAFKA_CONSUMER_GROUP | batch-ao_-normalizer-v1 | batch-ao_-matcher-v1 (base) |
| Replicas | 1 | 1 |

The user confirmed assigned prefix `batch-ao_`; all example topic/group names above satisfy it. Topic/group permissions must cover these names. Broker credentials are entered privately and shared between the deployments only as authorized by the team. `SCRAM-SHA-512` is the Python client spelling; the platform UI may display underscores.

Create/verify these four topics on the actual connected broker before starting the new flow. The current matcher supports multiple-partition topics. The table shows the current normalization/matching/control bindings; scoring evidence-v2 and RQI add two more active streams:

| Topic | Partitions | Purpose |
| --- | --- | --- |
| batch-ao_-positions | Keep existing count | Raw simulator positions (already used in live proof) |
| batch-ao_-positions-normalized | 2 (user-confirmed) | Normalized input/history for matching |
| batch-ao_-positions-matched-scoring | 2 (user-confirmed) | Matched/unmatched output records |
| batch-ao_-sim-control | Keep existing count, or 1 for a new topic | Per-run synthetic clock/lifecycle |

Use broker-approved replication and retention, and `cleanup.policy=delete`, not compaction. Preserve **all normalized input from offset 0 on every partition** during this prototype: matching reconstructs from retained history. Do not delete/recreate the input topic, truncate it or reset group offsets as a recovery workaround. The input partition count must remain fixed while a run is active; changing it changes key ownership. The worker checks layout on assignment and heartbeat and fails on change rather than silently mixing state. No application code invokes topic creation; both workers and the publisher preflight required topics without requesting named-topic auto-creation. Disable broker auto-topic creation if provisioning must also be enforced during deletion/recreation races; the producer cannot guarantee that broker policy.

This table covers four of the six current active logical topics and two of four worker deployments; the control topic is included. Original topics retained after recovery can add to the physical topic count; include them in the budget. Confirm overall workspace/partition/connector limits before adding the remaining stages. Reference geometry is a versioned truth-free bundle in the image, not an extra Kafka topic in this increment.

## Build and configure in Condense

1. Pull this commit in the actual application build checkout and confirm the Docker build context includes schemas and config. The earlier nested checkout caused a root mismatch; do not assume a terminal `cd` changes the publisher root.
2. Import/update `deploy/condense/road-qi-variables.json` to add ROAD_QI_STAGE while preserving configured values and the built-in title. This file contains declarations only, no credentials.
3. Build/publish the next unused application version (e.g. 0.0.5 if unused; user screenshot shows the previous matcher attempt on 0.0.4). Docker now starts `adapters.condense.app`; normalize remains the default. Deploy/update the existing normalizer to the new version and keep one active normalizer on its group.
4. Create a second deployment with title `road-qi-matcher`. Use `deploy/condense/road-qi-matching-variables.json` for its declarations and fill values according to the table. Set ROAD_QI_STAGE=match; do not reuse the normalizer consumer group. Same built image can serve either stage because role is a runtime environment variable.
5. Start with CPU request 100m/limit 300m and RAM request 256 MiB/limit 512 MiB for matching as proposed dev allocations, then monitor actual usage. Memory/replay time scale with retained history. These values are not load-tested sizing guarantees.
6. Check logs. Normalizer emits position_output_confirmed; matcher emits matching_assigned, matching_replay_complete when reconstructing, and matched_position_output_confirmed with matched/unmatched status. Both Kafka workers emit a heartbeat every 30 seconds, even when idle. Startup subscription logs are not broker-readiness proofs. Poll logs include a symbolic Kafka error code, without raw broker/error payloads or credentials.

The effective matcher consumer group appends a 12-character fingerprint of the algorithm, references, matching parameters, input/output topics and their partition counts to the configured base. The assignment log displays the effective group. This makes geometry/parameter changes use a separate replay namespace instead of mixing incompatible state. Grant permissions for that prefixed group. Changing group/config intentionally reprocesses retained input and may republish records with existing stable event IDs; output consumers must upsert/dedupe.

## Start the publisher from the Condense development terminal

From the repository checkout, install the project (do not assume the deployed container's environment or packages are present in the development terminal):

```sh
python3 -m venv /tmp/road-qi-publisher
/tmp/road-qi-publisher/bin/python -m pip install '.[kafka]'
```

Set these **non-password** variables in that terminal using the team's connection details. Replace placeholders before running:

```sh
export KAFKA_BOOTSTRAP_SERVERS='<reachable-broker:port>'
export KAFKA_SECURITY_PROTOCOL='SASL_PLAINTEXT'
export KAFKA_SASL_MECHANISM='SCRAM-SHA-512'
export KAFKA_SASL_USERNAME='<assigned-username>'
export KAFKA_TOPIC_PREFIX='batch-ao_'
export KAFKA_INPUT_TOPIC='batch-ao_-positions'
export KAFKA_CONTROL_TOPIC='batch-ao_-sim-control'
```

If KAFKA_SASL_PASSWORD is absent, the publisher prompts privately through the terminal. Do not put the password in git, screenshots or a command. Runtime variables configured in the deployment form are not assumed to be inherited by this shell. For another assigned protocol, use its actual supported authentication/certificate configuration.

First run one finite accelerated cycle:

```sh
/tmp/road-qi-publisher/bin/python -m sim.publish --cycles 1 --speedup 10
```

Then run continuously at real-time speed (Ctrl-C stops):

```sh
/tmp/road-qi-publisher/bin/python -m sim.publish --cycles 0 --speedup 1
```

The default scenario emits 1,108 position events per cycle over roughly 12 minutes of scenario time. Acceleration changes wall-clock pacing only; vehicle distance, speed and scenario event time remain physically consistent. Every process invocation gets a unique run namespace, and each cycle a new run/trip namespace, avoiding an implicit end-to-start teleport in one journey. Event time starts at real UTC for the first run and never rewinds between accelerated cycles. Seed controls signals; operational timestamps reflect actual emission.

Delivery is confirmed before advancing. Bounded exponential retries preserve event bytes/IDs within a process, with broker reconnect handled by the Kafka client. An unconfirmed send may have arrived, so duplicates remain possible. Process restart creates a new run; it does not resume a partially published run. The publisher emits started/running/ended clock events and best-effort paused on interruption. Ended means source delivery completed, **not** that all downstream stages consumed/finalized the run. Cross-topic ordering/finalization barriers and event-time watermarks are not implemented here; no scoring finalization relies on these controls yet. Lateness/finalization flags default to proposed dev values 5/10 seconds and are configurable on the CLI.

Only position events enter the raw topic. Clock records use the separate control topic keyed by run. Ground truth/manifests are never sent to the inference topics. The default geometry matches the packaged reference bundle; custom --scenario geometry requires a corresponding reviewed reference-bundle change and a rebuilt matcher image.

## Inspect and verify

For current outputs select positions-matched-scoring or rqi-segments, not the old matched-v2 topic. See TOPICS_AND_FRONTEND.md for frontend data paths. Use broker **Messaging -> Batch fetch** (the actual available UI) with a separate prefixed inspection group, each partition in turn, the first available offset, count 10 and String format. JSON is serialized as UTF-8 string values. **Messaging -> Publish Message** can still send individual test positions; the Applications editor's Publish Application control publishes code, not messages.

For raw -> normalized, find the same source event ID and speed_mps = speed_kmh / 3.6. For matched output, find source_event_ids containing that ID, source_position carrying the normalized payload, segment_id/direction_id, along_segment_m, match_quality and explicit matched/unmatched reasons. The S1 path should traverse HW_APPROACH -> HW_SLOW -> HW_RECOVERY. Missing GPS evidence reduces confidence; ambiguous/boundary observations remain explicitly unmatched, not assigned invented coverage. Match output is not RQI or a diagnosis of physical road damage.

To prove recovery on Condense: finish a finite run, note committed offset/output IDs and effective matcher group, restart only the matcher, confirm replay does not republish the committed prefix, then start a new finite cycle and confirm new output continues. Finally test interruption/restart during a run, comparing unique output IDs to the uninterrupted fixture expectation. Duplicate IDs are allowed only under the documented at-least-once crash window. Preserve the input history; do not reset offsets. Local unit/transport doubles test these cases, but the actual broker rebalance/restart proof remains an integration gate.

## Manual UI smoke test and observed result

In Broker Messaging -> Publish Message, select raw topic `batch-ao_-positions`, key `TRUCK_001`, String format, empty headers, and paste the JSON object below into Value (no outer quotes or Markdown). Replace event/run/trip IDs before each independent test. For a current-time test set all four timestamps to the same actual UTC time; the fixed example is synthetic and must not be used for latency measurements.

```json
{
  "schema_version": "1.0",
  "event_type": "position",
  "event_id": "ui-test-008",
  "sim_run_id": "ui-test-run-008",
  "producer_id": "condense-ui-test",
  "asset_id": "TRUCK_001",
  "trip_id": "ui-test-trip-008",
  "timestamp": "2026-11-29T00:00:00.000Z",
  "event_time": "2026-11-29T00:00:00.000Z",
  "ingested_at": "2026-11-29T00:00:00.000Z",
  "processed_at": "2026-11-29T00:00:00.000Z",
  "revision": 1,
  "payload": {
    "latitude": 12.97,
    "longitude": 77.59,
    "speed_kmh": 72,
    "heading_deg": 90
  }
}
```

Both ingested_at and processed_at are **required in raw input before validation**, even though normalization replaces them. An earlier assistant sample omitted these fields and caused invalid_position_dropped. Keep raw and normalized contracts distinct: do not add speed_mps or matcher fields to raw input. See ../schemas/position.json and ../fixtures/valid/position.json.

Expected progression: normalizer position_output_confirmed -> matcher matched_position_output_confirmed -> increased received/published counters on partition 0 for this key. Inspect the matcher's actual output topic, not the raw input topic. Batch fetch: current positions-matched-scoring output, separate group such as batch-ao_-inspect-003, partition 0, first available offset, count 10, String. The historical ui-test-005 result on matched-v2 at offset 0 retained source ID/run/trip and source speed 72 km/h -> 20 m/s, matched HW_APPROACH east, synthetic-highway-v1, distance zero, quality 0.5. GPS evidence unknown/no checks and null gradient are explicit limits, not fabricated evidence. Quality is not a calibrated probability.

Do not use the actual normalizer/matcher group for inspection. Manual fetch does not remove records. The portal once returned zero despite First=Last=0 and Size=1, then fetched the same retained record successfully; no cause was established. Equal first/last displayed offsets alone do not establish emptiness. Live subscription showed an active Unsubscribe control but no messages; to test it, subscribe first, publish fresh unique raw input, and correlate a **new** matcher delivery confirmation/counter increase. If delivery is confirmed but display remains empty, compare exact output topic/cluster and use an independent Kafka reader; do not recreate topics or reset offsets based on a blank viewer.

## History-loss incident and fresh-stream recovery

The original normalized input's partition 0 First Offset was 3. Source check_history rejects any low watermark other than zero, or an end offset below the committed-next offset, with matching_history_missing; do_not_reset_offsets_to_bypass. The original reported retention 0.020833333333333332 days is 30 minutes, which supports expiry as the cause. Increasing retention does not recover already deleted records. Rebuilding the same code or selecting a new group cannot recreate lost state.

For this bounded demo, seven-day retention was advised if allowed by the broker/team; actual saved settings must be checked. Keep cleanup.policy=delete and preserve all normalized records from zero, within the 100,000-record-per-partition cap. Finite retention still eventually invalidates offset-zero recovery, so this is temporary development capacity, not production checkpointing.

If history has already expired:

1. Preserve original topics/group offsets and inspect retention/cleanup settings first.
2. Provision a fresh normalized/matched topic pair with two partitions each, suitable retention and permissions. The session used advice for batch-ao_-positions-normalized-v2 and batch-ao_-positions-matched-v2; matched-v2 storage is now screenshot-confirmed. Do not reuse those same names for a future fresh stream if they already contain history.
3. Coordinate normalizer output -> fresh normalized topic, matcher input -> that same topic, matcher output -> fresh matched topic. Raw input remains batch-ao_-positions. Check fixed layout, stage settings and credentials privately.
4. Apply runtime changes/restart as required by Condense; no source rebuild is needed solely for topic values. A changed fingerprint selects a new replay namespace automatically. Start a new source run: already committed raw inputs do not automatically republish.
5. Verify both assignments and fresh output, then inspect stored results. Do not claim old sessions were restored; this starts a fresh stream/run.

Repeated startup logs or pod-deletion notices alone do not prove readiness or identify the platform cause. matching_assigned means assignment/history checks passed at that moment; heartbeat zeros mean no handled records in that runtime. normalizer_heartbeat under the matcher title indicates the wrong role. Later successful delivery supersedes the earlier immediate blocker, while live restart/rebalance recovery still requires testing.

## Recovery and limits

The matcher subscribes through the normal consumer group API. On assignment it reads each assigned partition’s committed-next offset and broker watermarks, requires low offset 0 on each, and explicitly reads each from offset 0 into independent matcher/dedupe state. Offsets must be contiguous within each partition; cross-partition delivery can interleave. The committed prefix reconstructs state/dedupe without output or commits; new input is published and acknowledged before its offset is synchronously committed. Rebalance discards local state and reconstructs on the next assignment. Output failure or commit failure exits the process; reusing dirty in-memory state is forbidden. A crash between delivery and commit may duplicate a stable-ID output. Kafka is the retained recovery source here, not a claim of durable local disk or exactly-once transactions.

Malformed records, wrong asset keys and late/equal-time observations are counted/logged and dropped with offset advancement. Exact duplicate source identities do not advance matching state. Reused source identity with different content is fatal. Late corrections/revisions and arbitrary out-of-order feeds are unsupported; this first ordered simulator slice is not the full watermark/reordering implementation. History holes/truncation stop matching rather than invent continuity. Normalizer, publisher and matching producer explicitly use the librdkafka consistent CRC32 key partitioner. Nonempty asset_id keys must follow that mapping in normalized input; routing an asset to another partition fails closed. This keeps a vehicle’s entire session on one partition, without requiring a global cross-partition ordering. The default three synthetic trucks happen to hash to partition 0 with two partitions, so an idle partition 1 can be normal; multi-partition tests include a fourth vehicle to exercise partition 1.

The implementation bounds reconstruction/state to 100,000 input records per partition; it fails closed at that budget and does not silently evict dedupe/history. No automatic expiry of old sessions is enabled. This is suitable for a bounded hackathon demo; long-running production operation still needs durable checkpoints/outbox, bounded dedupe and retention management. Topic deletion/recreation and manual offset rewinds are outside the supported recovery contract. New streams must be provisioned and validated deliberately. No RQI, pass aggregation, route ranking, API or UI is added by this increment.

## Historical two-partition correction after deployment feedback

The user reported both normalized and matched topics have two partitions, and screenshot showed road-qi-matcher 0.0.4 in Error. The prior single-partition guard is removed; independent reconstruction/offset tracking now supports both partitions. This fix was pushed as 1f7ba9c and later matching output was confirmed live. The partition fix itself needs no migration or offset reset. A separate missing-history incident subsequently required the fresh-stream recovery section above; do not confuse the two causes. A changed algorithm/layout fingerprint creates a fresh matching group and republishes the retained history with stable output IDs. Inspect both partitions when fetching results.

The screenshot also placed SASL_PLAINTEXT in KAFKA_SSL_CA_LOCATION. Clear that field: it is a filesystem certificate path, not the protocol. The client now ignores this optional field for non-TLS protocols; SASL_SSL/SSL still honor it. The reported coordinator SASL/transport error has not been proven resolved by the partition fix; if it recurs, compare authentication values with the working normalizer and inspect advertised coordinator reachability. No live authentication test was performed for this fix.
