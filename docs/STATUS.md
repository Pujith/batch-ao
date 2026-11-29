# Delivery status — 29 November 2026 (IST)

## Latest: scoring increment ready for deployment

Finite live pipeline run now verified from both uploaded logs: 1,108 new normalized/matched outputs, 1,100 matched and eight explicit unmatched, no application errors. Subsequent matcher restart replayed 1,110 cumulative inputs and published zero old outputs. Current normalized input is the newly retained canonical topic; the earlier v2 setup below is historical.

Implemented locally: pass_observation/rqi_segment schemas and samples, candidate-excluding journey baseline, moving/stop separation, independent-vehicle evidence and proposed speed-only RQI, explicit synthetic traffic upper-bound export and scenario-clock reevaluation. New passes/rqi roles require explicit proposed-dev profile and one ordered evidence stream pinned to partition 0 (two-partition topics supported). No normalizer changes. Deployment/live scoring and full-spec confounders, timeout/watermarks, production recovery and frontend remain open. See [SCORING_RUNBOOK.md](SCORING_RUNBOOK.md).

The following sections retain the earlier single-message milestone and historical failure context; scoring runbook supersedes their pre-scoring next-work list.

Read [TEAM_HANDOFF.md](TEAM_HANDOFF.md) first for teammate/AI onboarding, role explanations and the documentation map.

## Verified live evidence

User logs plus broker screenshot/full JSON now confirm a single synthetic raw -> normalize -> directed match -> stored Kafka result. Corrected input ui-test-005 became a matched_position with source identity preserved and 72 km/h converted to 20 m/s. Matcher output is visible on batch-ao_-positions-matched-v2, partition 0 offset 0, key TRUCK_001. It matches HW_APPROACH east on synthetic-highway-v1, with distance zero and heuristic quality 0.5; GPS quality is unknown and gradient unavailable. This is synthetic development matching, not real-road accuracy or RQI proof.

Normalizer logs are currently labelled road-qi by the user; earlier screenshots used road-qi-v2 (0.0.2). road-qi-matcher is a separate Transform selected with ROAD_QI_STAGE=match in the shared image. Latest logs confirm two input/output partitions, both assigned, effective group batch-ao_-matcher-v1-d38f32e36c14; partition 0 received/published one event with next_offset=1 and no drops. Partition 1 idle is expected for this key. Exact latest image tags/SHA and full runtime environment inventory were not independently inspected.

Broker UI supports Publish Message, Batch fetch and Live subscription. Applications Publish Application builds/publishes code, not messages; Test Your Application is absent in the observed editor. Batch fetch eventually returned the matched record after earlier zero results; cause unknown. No portal defect is established. Credentials remain private.

## Deployment troubleshooting outcome

- Two-partition compatibility fix 1f7ba9c was pushed after streaming increment 490400b. Independent replay/state and CRC32 key routing replace the old single-partition guard. Normalizer heartbeats under a matcher title initially indicated wrong runtime role; subsequent matching logs/output establish actual matching behavior.
- Original normalized topic began at offset 3 and failed matching_history_missing. Reported retention was 30 minutes. Recovery guidance was fresh normalized-v2/matched-v2 topics, coordinated bindings, fresh source runs and seven-day retention if permitted. Matched-v2 output is screenshot-confirmed; actual saved retention and full binding inventory remain to verify. Preserve existing topics/offsets. See runbook for recovery prerequisites.
- First assistant-provided raw sample omitted required ingested_at/processed_at and was dropped; corrected ui-test-005 succeeded. Raw invalid records remain visible on the raw topic even after deliberate drop/commit.
- Optional CA field must be blank for current SASL_PLAINTEXT configuration, not the protocol string. Client ignores optional CA paths for non-TLS. Earlier transport/authentication/reset messages are historical; successful later output is evidence of working delivery then, not a guarantee against recurrence. Pod-deletion events were not inspected.

## Implementation and validation

Implemented: paced continuous/finite synthetic publisher and clock controls; shared-image normalize/match roles; six contracts/fixtures; directed synthetic geometry matching; per-partition retained-input reconstruction/dedupe; output acknowledgement before synchronous input commit; fingerprinted group namespaces; idle heartbeats and topic/layout checks.

47 tests passed locally for 1f7ba9c on Python 3.14, including 1,108-event transport flow (1,100 matches/eight unmatched), replay at offset 500, two-partition four-vehicle replay/callback/routing checks, delivery/commit failures, schema and publisher behavior. Transport tests use broker doubles and installed confluent-kafka types. A wheel installed outside the checkout resolved schemas and reference bundles. Local Docker daemon access was denied; Condense operation is supported by user-supplied evidence. No new application tests were needed for this documentation-only update.

Live continuous simulation, load, rebalance/restart reconstruction and crash duplicate identity remain unverified. Replay requires complete uncompacted input from offset 0, fixed layout and contiguous offsets, and fails at 100,000 records per partition. Retention extension is temporary capacity, not durable checkpoints. No exactly-once claim, production outbox, full watermarks, late revisions, traffic publishing, pass/slowdown/RQI, routes, API or UI yet. Fixed manual test event time was future relative to operational ingestion; do not treat it as latency validation.

## Next work (deferred by owner)

1. Verify saved retention/bindings and workspace budget; preserve current working deployments.
2. Run finite simulator cycle, inspect raw/normalized/matched and control outputs, then continuous mode.
3. Restart matcher with same configuration/group and retained history; prove committed prefix reconstruction without republishing, then continuation and interruption behavior.
4. Implement journey/pass contracts, stop-separated statistics, slowdown/traffic evidence and RQI under accepted spec.
5. Add durable recovery, complete clock/watermark finalization and later route/alert/BFF/frontend stages.

Accepted build specification remains unchanged. Detailed operations: [STREAMING_RUNBOOK.md](STREAMING_RUNBOOK.md).
