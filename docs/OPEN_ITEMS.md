# Open items and deployment gates

Updated 29 November 2026 (IST). Implementation baseline `afd69ae`. [STATUS.md](STATUS.md) records completed evidence.

## Immediate demo work

1. Import the updated source declarations, including `KAFKA_DECISIONS_TOPIC`, `KAFKA_CONSUMER_GROUP` and optional `ROAD_QI_SIM_SPEEDUP`. Preserve declarations for the other roles in shared drafts. Publish a new image from main.
2. Roll out matcher, passes, scorer and decisions first, then simulator. Check replay/assignment and source confirmation logs. The extended matching reference changes configuration fingerprints. Required retained history must still exist.
3. Verify `sim_route_accepted ... asset=TRUCK_004 route=R_B`, matched DETOUR_1/2/3 observations, JOB_9924 planned route R_B, and final delivery status in the same run. Latest rerouting has offline proof and awaits live proof.
4. Rehearse the Vercel frontend against Render in live mode using **Exit demo**. Confirm REST/SSE, CORS, new-run selection and route-change text. Built-in `?demo=1` fixtures bypass the Kafka feed.
5. Record the demo and retain its source run ID and fetched output. Confirm all required submission artefacts and AI/reuse disclosures.

## Infrastructure and recovery

- Render Kafka connectivity and fresh processed output were independently checked. Verify restart reconstruction, free-service wakeup and actual memory use. The one-process in-memory projection has no durable database.
- Inventory actual deployment/image versions, topic counts and effective retention. Six intended deployments and seven active topic names fit the stated limits only if other workspace components leave sufficient capacity.
- Normalized one-day retention is user-reported. Other topics' current overrides remain unverified. Offset-zero matching/scoring recovery cannot reconstruct expired records.
- Validate Docker builds in the deployment environment. Local tests used Python 3.14; root images use Python 3.12. Keep secrets in host/deployment settings.
- Test the PWA service worker and offline experience on its deployed HTTPS origin.

## Later product and engineering work

- Real Indian-road pilots and measured maintenance, ETA and driver-comfort outcomes.
- Real traffic, GPS quality, gradient, vibration, tyre and vehicle-health evidence; distinguish road slowdown from other causes.
- Hazard, health, maintenance and idle inference stages. Their current UI fixtures do not demonstrate deployed telemetry processing.
- Durable processor checkpoints/outbox and BFF projections, full event-time watermarks/revisions, source restart semantics and sustained load/rebalance/crash proofs.
- General navigation, dispatch input, stop reordering and broader route acceptance beyond the bounded synthetic candidate network.

The accepted specification records intended scope. Completed live milestones include normalization/matching, pass/RQI scoring, original delivery decisions and Render Kafka ingestion. The fourth-truck deployment remains the immediate gate. See [SIMULATOR_RUNBOOK.md](SIMULATOR_RUNBOOK.md).
