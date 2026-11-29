# Delivery status — 29 November 2026 (IST)

Current topic/frontend reference: [TOPICS_AND_FRONTEND.md](TOPICS_AND_FRONTEND.md). Team starting point: [TEAM_HANDOFF.md](TEAM_HANDOFF.md).

## Latest: frontend and Phase 2 (29 November 2026)

| Area | State |
| --- | --- |
| Web dashboard and driver PWA (Phases 1 to 3 UI) | Built, typecheck and build pass, checked in a browser against mock data, a file replay of real output and the live topics. Separate web/API deployments are user-reported; PWA offline mode and service worker remain untested |
| BFF (`api/`) | Mock, Kafka and replay sources; reads live RQI and matched positions read-only; verified against the live broker once |
| Phase 1 data | Real end to end (observed run `e2e-phase1`). Hazard stage missing |
| Phase 2 stage (`decide`) | Code, contracts, hardcoded jobs, BFF support, 120 tests passing. **Not deployed**; `job-decisions` topic exists, one Condense Transform pending: [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md) |
| Phase 3 data | Mock only (no health or idle stage); truth versus detected and BFF health are real |
| Frontend deployment | Combined root-level Vercel deployment for web + mock BFF; Kafka reader remains a separate architecture; gates in [FRONTEND_DEPLOYMENT_HANDOFF.md](FRONTEND_DEPLOYMENT_HANDOFF.md) |

## Live, user-supplied evidence

All four roles are deployed/running: normalize, match, passes, rqi. Current bindings are raw positions -> canonical normalized -> matched-scoring -> road-evidence-v2 -> rqi-segments; simulator also writes traffic/clock evidence into evidence-v2 and source lifecycle into sim-control.

| Milestone | Evidence |
| --- | --- |
| Finite ingestion/normalization/matching | Publisher 1108 records; uploaded logs 1108 new outputs, 1100 matched/eight unmatched |
| Matched stored record | Earlier ui-test-005 output fetched in broker UI, preserving provenance and 72 km/h -> 20 m/s |
| Basic matching restart | Replay target/completion 1110, replayed=1110, published=0 |
| Pass aggregation | Latest logs: 1108 additional matched inputs -> nine new passes, cumulative 18 |
| RQI computation | Latest logs: HW_SLOW poor, HW_RECOVERY good, HW_APPROACH unknown |
| RQI role reconstruction | Nine prior evidence records replayed with zero republished output |
| Fresh scorer progress | 25 new evidence inputs -> 51 score updates/reevaluations; not 51 independent votes |

Latest numeric RQI payload was read through the BFF (HW_SLOW poor with three vehicles, confidence 0.16, RQI 0 = maximum proposed speed penalty) and displayed in the dashboard; it was not fetched in the broker UI. Scoring outputs are proposed heuristics on synthetic geometry, not real-road accuracy or physical roughness proof. Worker image source SHAs and full runtime env inventory not independently inspected. Guidance version is 0.0.7; new repository commits do not imply automatic deployment.

## Implemented locally and committed

Eight strict contracts (position, normalized position, reference, matched position, traffic, clock, pass and RQI), deterministic source/publisher, metric directed matching, pass/reference/moving-stop handling, independent-vehicle speed-only RQI, explicit traffic feed and freshness/recovery logic. Optional evidence publisher copies controls and synthetic density upper bounds to evidence. Pass/scorer workers use explicit proposed-dev profile. Latest routing fix supports default two-partition evidence topics by pinning writes to partition zero; current live evidence-v2 has one partition.

57 local tests passed (about eight seconds), including complete S1 behavior, missing/dense/late traffic, independent support/dedupe, stops, expiry, replay suppression, output/commit failure and pinned evidence routing. Local transport tests use broker doubles. Docker daemon is inaccessible locally; user-reported Condense build succeeded after organizer mirror fix. No new application tests are needed for this documentation-only topic/frontend guide.

## Recovery/retention limits

Replay requires complete uncompacted offset-zero history, fixed layout and at most 100000 records per input partition. It does not use durable checkpoints/outbox and is not exactly once. Reported initial 30-minute retention caused history loss; current normalized is reported one day. Matched-scoring/evidence-v2 retention increase was requested but not confirmed in the supplied evidence. Output retention must also suit dashboard rebuild/history needs. Prefix, TLS/CA, role/build-root, raw-envelope and UI line-count troubleshooting is recorded in the runbooks/AI_USAGE.

## Next

1. Deploy the Phase 2 `decide` stage (one Transform; the `job-decisions` topic exists) and set `KAFKA_DECISIONS_TOPIC` on the BFF; prove it live.
2. Deploy and verify the combined root-level Vercel project; for Kafka mode, choose an always-on reader host and check broker reachability/TLS, then run the handoff checklist.
3. Verify effective retention, topic/workspace counts (ten-topic ceiling) and bounded demo operation; final integration/demo recording.
4. Later: hazard stage, health join and idle stages (Phase 3 on real data), full confounders, stop zones/timeouts, revisions/watermarks, durable recovery, stretches.

The accepted build specification remains unchanged; it describes intended scope beyond today's implemented slice.
