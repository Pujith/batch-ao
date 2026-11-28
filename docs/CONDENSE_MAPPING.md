# Condense mapping — 29 November 2026

| Logical stage | Execution/owner | Input/key | Output/key | State/recovery |
| --- | --- | --- | --- | --- |
| Synthetic source | sim.publish in Condense development terminal (or another authorized generator host) | Packaged synthetic scenario | Raw positions keyed asset_id; separate controls keyed sim_run_id | Unique process/cycle namespace; bounded same-ID retry; no partial-run resume |
| Normalize | Condense road-qi (earlier road-qi-v2); shared image defaults ROAD_QI_STAGE=normalize | batch-ao_-positions / asset_id | batch-ao_-positions-normalized-v2 / asset_id | Stateless; acknowledged output before sync input commit; at-least-once duplicate window |
| Directed match | Live road-qi-matcher deployment ROAD_QI_STAGE=match | batch-ao_-positions-normalized-v2 / asset_id | batch-ao_-positions-matched-v2 / asset_id | Per-partition run/asset/trip state reconstructed from retained offset-zero input to committed prefix; fingerprinted group namespace |
| Reference lookup | Packaged config/reference-segments.dev.json, loaded inside matcher | Truth-free directed synthetic geometry | No separate Kafka output | Immutable with image; parameters/geometry fingerprint changes group namespace |
| Clock lifecycle | sim.publish | Scenario progression | batch-ao_-sim-control / run | Validated source sequence; downstream watermark/end barrier integration still open |

The matching worker does no cross-key road aggregation or joins. Grouping passes by segment, quality evidence, health attribution, route/alert decisions and BFF materialization remain future stages and must execute according to the accepted spec’s Condense boundary.

User logs and fetched matched-v2 output confirm one live normalization/matching test (ui-test-005 -> HW_APPROACH east). Continuous source publishing and live recovery remain outstanding. See TEAM_HANDOFF.md for evidence and naming history. A source topic must retain the complete uncompacted ordered history for this prototype’s recovery. No ephemeral disk checkpoint, durable database, exactly-once output or generic late-revision support is claimed. Multi-partition recovery is locally tested, with live proof still outstanding. See STREAMING_RUNBOOK.md for the 100,000-record per-partition bound, failure policies and actual broker restart acceptance steps, and CONNECTOR_BUDGET.md before adding a deployment.
