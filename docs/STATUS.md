# Delivery status — 29 November 2026 (IST)

## Latest increment — contracts and directed matching

- Documentation refresh committed/pushed as d69eb78 before implementation.
- Added six Draft 2020-12 contracts (position, normalized position, reference segment, matched position, segment traffic, simulator control), executable fixtures, semantic validation, pure directed matching and an offline CLI. Position normalization validates input/output and retains source provenance. Simulator references now use complete envelopes.
- Verification: 27 tests passed locally; offline generator -> normalizer -> matcher processed all 1,108 positions (1,100 matched, eight explicit unmatched diagnostics under proposed dev thresholds). This demonstrates fixture behavior, not real-world accuracy. A wheel was built and installed outside the source checkout; all six schemas and the default simulator scenario resolve from the installed package. Tests ran on local Python 3.14; Condense Python 3.12 compatibility of new dependencies remains unverified.
- Existing Condense 0.0.1 does not include this increment. Docker entrypoint remains normalization; new runtime deps/schema files require rebuilding. Matching state is in memory, requires ordered inputs and has no durable replay/late-correction adapter yet.

## Evidence and completed work

- Verified in source: deterministic offline simulator, position validation, Kafka normalization worker, Python 3.12 Dockerfile and pinned confluent-kafka dependency. Current verification includes 27 local tests and the 1,108-event offline matching proof.
- User supplied Condense screenshots: Python 3.12.14 development runtime; road-qi Transform version 0.0.1 has Build Complete and Published badges. A subsequent deployed instance shows Error. Neither successful Kafka processing nor the reason for that runtime error has been established.
- The missing-Dockerfile publish blocker is resolved according to the user and subsequent successful build screenshot. Exact remote folder changes were not verified. Do not repeat the earlier speculative parent-folder fix as a pending task.
- Commit 9d45557 added the ten-variable import template and instructions; its push to main succeeded. Template keys/types match the sample downloaded from Condense. Live import and populated runtime values remain unverified.
- User reports a friend is setting up Kafka. Broker/authentication, assigned prefix, topic provisioning and permissions remain integration dependencies, not confirmed values.

## Work split and next steps

| Owner/workstream | Next work | Completion evidence |
| --- | --- | --- |
| Friend — Kafka setup | Establish endpoint reachable from deployed Condense workers, protocol/auth, assigned prefix and topic/group permissions; provision approved raw/normalized topics | Connection configuration entered privately; worker can consume and publish |
| Application/config | Import variable declarations, verify runtime fields, supply values, update published version if required | Required variables available to running worker; inspect logs to resolve Error |
| Broker-independent development | Initial contracts/fixtures and directed matching implemented locally; next implement journey/pass and slowdown logic against the accepted build spec | 27 tests and offline proof; truth kept separate, no real-road accuracy claim |
| Stateful integration gate | Prove durable store/recovery and replay handling before wiring stateful scoring into production deployment | Restart/replay test preserves state and handles duplicate events correctly |
| Simulator ingress | Add Kafka publishing/pacing/retries to existing local generator | Known fixture event IDs appear in raw input and normalized output |
| Later app views | Build API/UI against clearly labelled synthetic processed-output fixtures once contracts stabilize | UI consumes decision contracts; processing/ranking stays on Condense |

Suggested next development task: journey/pass contracts, stop-separated statistics and slowdown observations. Initial contracts and directed matching are implemented as described above. Kafka setup need not block those tasks; it still blocks the live pipeline proof. The current worker normalizes positions only and does not calculate RQI.

## Remaining scope

Remaining wire contracts, deployed matching adapter, journey/pass state, live traffic context, slowdown evidence and RQI, durable checkpoints/outbox/replay handling, route ranking/alerts, simulator Kafka ingress, BFF materialization and frontend are not implemented. PostgreSQL reachability and native geospatial dependency compatibility are unverified. Build success does not prove state durability, broker access or physical road-condition accuracy.

The accepted scope remains docs/CONFIGURE26_BUILD_SPEC.md. No feature priorities were removed by this status update. Do not store credentials in documentation or git.
