# Delivery status — 29 November 2026 (IST)

## Verified or reported live

- User screenshots show road-qi-v2 Transform version 0.0.2 Running. User supplied normalizer_started/position_output_confirmed logs and broker output records: 90 km/h -> 25 m/s, then UI-published ui-test-001 at 72 km/h -> 20 m/s with source producer/ID provenance. This establishes live normalization behavior; exact deployed image SHA and older instance status were not independently inspected.
- User confirmed assigned prefix batch-ao_ and SASL_PLAINTEXT. Broker UI exposes Messaging Publish Message and Batch fetch; the Applications editor does not expose the documented Test Your Application controls. Credentials remain private. The earlier Dockerfile discovery/error and missing-topic reports are historical; exact provisioning steps were not reported.
- Earlier implementation/docs commits d69eb78 and ecf933b were pushed successfully. The streaming increment was pushed as 490400b. User subsequently attempted matcher 0.0.4; a two-partition compatibility fix is being prepared.

## Current deployment feedback and fix

- User confirms normalized and matched topics have two partitions each. Screenshot shows road-qi-matcher Transform/image 0.0.4 in Error with expected topic bindings and stage=match. The prior single-partition guard explains the fatal partition error.
- Updated matching to maintain independent state/offset replay per assigned partition. Configuration fingerprint includes partition counts; CRC32 asset-key ownership is enforced and all producers explicitly select consistent partitioning. The publisher no longer rejects multiple partitions. Preserve topic history and counts; do not delete/recreate topics.
- Screenshot also set KAFKA_SSL_CA_LOCATION to the protocol string. It should be blank for SASL_PLAINTEXT. Client now ignores optional CA paths for non-TLS protocols. The coordinator SASL/transport error remains unverified and may need separate diagnosis.
- 47 tests pass locally, including multi-partition full-stream/replay with regressing cross-partition time, distinct-commit assignment, mispartitioned-key, layout-change and CA/protocol regressions. New image/live matching proof still outstanding.

## Previous streaming increment

- Added paced, continuous synthetic Kafka publishing, finite accelerated cycles, bounded retries, private password prompting, clock/lifecycle output and graceful interruption. Separate control topic; no ground truth enters inference topics.
- Added a matching deployment role in the shared image, default-normalize backward compatibility, versioned truth-free geometry and role-specific JSON environment declarations.
- Matching reconstructs from complete retained input independently per partition on assignment, suppresses output for committed history, dedupes normalized retries and acknowledges output before committing new input. Fingerprinted consumer groups isolate incompatible geometry/parameter/topic changes. Missing/truncated history, offset gaps and a 100,000-record per-partition budget fail closed. Invalid/late/equal-time records are counted/dropped; unsupported revisions do not fabricate matches.
- Normalizer and matcher now emit idle heartbeats and symbolic Kafka error codes. Required topics are preflighted; synchronous commit results are checked for per-partition errors. No raw passwords or broker error text are logged by application diagnostics.

## Validation and limits

42 tests passed locally on Python 3.14, including publisher pacing/control/retry/stop behavior; 1,108 raw -> normalize -> match records; restart reconstruction at offset 500; crash before delivery/after delivery before commit; duplicates, invalid/late inputs, history loss/budget and Kafka assignment callback integration. Uninterrupted fixture produces 1,100 matches and eight explicit unmatched observations. Kafka transport is represented by test doubles; installed confluent-kafka types are used for callback wiring. A wheel was built/installed outside the checkout; publisher imports, all six schemas and the truth-free matching bundle resolve. These results do not prove live broker/rebalance behavior or real-road accuracy.

Docker CLI exists but access to its daemon socket is denied in this session. No Docker build or live deployment was performed for this increment. New publisher/matching behavior and retained-input recovery require actual Condense verification. Pure matching is local-area, uses proposed development thresholds and does not infer physical road damage.

## Next steps / ownership

| Workstream | Next action |
| --- | --- |
| Condense deployment | Build next unused version; keep normalization and deploy one matching instance with ROAD_QI_STAGE=match |
| Kafka setup | Provision/verify four topics with verified fixed partition counts and prefixed group permissions; preserve normalized history from offset zero |
| Simulation | Run one finite accelerated cycle, inspect normalized/matched output, then continuous mode |
| Recovery gate | Restart matcher on broker, verify committed prefix is reconstructed without republishing, then verify new output and stable duplicate IDs across interruption |
| Core algorithm | Journey/pass contracts and stop-separated statistics, slowdown evidence, traffic context and RQI |
| Later app | Durable production checkpoints/outbox, full clock/watermark finalization, route/alert logic, BFF and frontend |

The current retained-log reconstruction is a bounded prototype recovery strategy, not a production checkpoint/outbox implementation. See [STREAMING_RUNBOOK.md](STREAMING_RUNBOOK.md) for constraints, commands and acceptance evidence. Accepted build specification remains unchanged.
