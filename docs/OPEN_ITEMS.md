# Platform integration gates — updated 29 November 2026 (IST)

User logs and output records confirm live normalization. Continuous publisher and Kafka matching are now implemented and locally tested; live deployment/recovery remain gates. See [STATUS.md](STATUS.md) and [STREAMING_RUNBOOK.md](STREAMING_RUNBOOK.md).

1. Build/publish the new shared-image entrypoint, retaining existing normalization by default and selecting ROAD_QI_STAGE=match only for the separate matching deployment. Verify actual build checkout/context and source version.
2. Verify four one-partition topics, allowed prefixed consumer groups (including the matcher's config-fingerprint suffix) and metadata/read/write/commit access. Keep normalized input uncompacted and fully retained from offset zero. No application code provisions topics.
3. Start finite publisher test from the Condense development terminal; check raw -> normalized -> matched outputs and clock records. Then verify continuous/accelerated modes and stop behavior on the actual broker. Editor/deployed runtime environment inheritance is not assumed.
4. Prove assignment/restart reconstruction and at-least-once output identity on Condense. Local tests cover delivery/commit crashes, but do not prove broker recovery. Never truncate history/reset offsets to bypass a matching failure.
5. Resolve durable production state/checkpoints/outbox, bounded dedupe and multi-partition processing before expanding beyond the 100,000-record single-partition prototype. Ordered input is required; late corrections and watermark/reordering are not yet integrated. Clock ended is not a downstream flush barrier.
6. Confirm resource utilization, connector/topic budget, supported native wheels/runtime and later BFF access. Local tests use Python 3.14; the deployment image is Python 3.12. Docker socket access is denied locally, so no container build/live test was performed here.

No processing has moved outside Condense to bypass the architecture. The publisher generates source data; normalization/matching are intended to execute as Condense workers. Core pass/slowdown/RQI/route/alert stages remain to implement under the accepted scope.
