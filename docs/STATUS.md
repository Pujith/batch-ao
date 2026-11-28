# Delivery status — 29 November 2026 (IST)

## Evidence and completed work

- Verified in source: deterministic offline simulator, position validation, Kafka normalization worker, Python 3.12 Dockerfile and pinned confluent-kafka dependency. Earlier verification recorded nine local unittest cases and 1,108 normalized fixture events; no tests were rerun for this documentation update.
- User supplied Condense screenshots: Python 3.12.14 development runtime; road-qi Transform version 0.0.1 has Build Complete and Published badges. A subsequent deployed instance shows Error. Neither successful Kafka processing nor the reason for that runtime error has been established.
- The missing-Dockerfile publish blocker is resolved according to the user and subsequent successful build screenshot. Exact remote folder changes were not verified. Do not repeat the earlier speculative parent-folder fix as a pending task.
- Commit 9d45557 added the ten-variable import template and instructions; its push to main succeeded. Template keys/types match the sample downloaded from Condense. Live import and populated runtime values remain unverified.
- User reports a friend is setting up Kafka. Broker/authentication, assigned prefix, topic provisioning and permissions remain integration dependencies, not confirmed values.

## Work split and next steps

| Owner/workstream | Next work | Completion evidence |
| --- | --- | --- |
| Friend — Kafka setup | Establish endpoint reachable from deployed Condense workers, protocol/auth, assigned prefix and topic/group permissions; provision approved raw/normalized topics | Connection configuration entered privately; worker can consume and publish |
| Application/config | Import variable declarations, verify runtime fields, supply values, update published version if required | Required variables available to running worker; inspect logs to resolve Error |
| Broker-independent development | Formalize position/reference/traffic/output contracts and deterministic fixtures; implement pure directed matching and journey/slowdown logic against the accepted build spec | Fixture-based correctness checks, truth kept separate, no real-road accuracy claim |
| Stateful integration gate | Prove durable store/recovery and replay handling before wiring stateful scoring into production deployment | Restart/replay test preserves state and handles duplicate events correctly |
| Simulator ingress | Add Kafka publishing/pacing/retries to existing local generator | Known fixture event IDs appear in raw input and normalized output |
| Later app views | Build API/UI against clearly labelled synthetic processed-output fixtures once contracts stabilize | UI consumes decision contracts; processing/ranking stays on Condense |

Suggested immediate development task: contracts and deterministic algorithm fixtures, then pure core calculations. This is sequencing advice, not completed implementation or a scope change. Kafka setup need not block those tasks; it still blocks the live pipeline proof. The current worker normalizes positions only and does not calculate RQI.

## Remaining scope

Full wire contracts, directed matching, journey/pass state, traffic context, slowdown evidence and RQI, durable checkpoints/outbox/replay handling, route ranking/alerts, simulator Kafka ingress, BFF materialization and frontend are not implemented. PostgreSQL reachability and native geospatial dependency compatibility are unverified. Build success does not prove state durability, broker access or physical road-condition accuracy.

The accepted scope remains docs/CONFIGURE26_BUILD_SPEC.md. No feature priorities were removed by this status update. Do not store credentials in documentation or git.
