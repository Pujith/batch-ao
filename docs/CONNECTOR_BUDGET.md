# Current topic and deployment budget — 29 November 2026

Current data reference: [TOPICS_AND_FRONTEND.md](TOPICS_AND_FRONTEND.md). Saved official rules explicitly limit connectors/components to ten. User reports a possible ten-topic cap; treat ten as the ceiling until organizer confirmation. Topic/partition counts are separate from connector counts.

## Four active processing deployments

| Component | Current evidence | Count |
| --- | --- | --- |
| New normalizer (latest exact display name not independently inventoried) | User confirms running; live normalized output verified | 1 |
| road-qi-matcher | Finite outputs and basic restart replay verified | 1 |
| road-qi-passes | Live 1108 new inputs -> nine new passes | 1 |
| road-qi-scorer (runtime stage rqi) | Live HW_SLOW poor / HW_RECOVERY good / approach unknown | 1 |
| IDE simulator process | Generates source positions/traffic/controls; not a separately deployed connector in this plan | Verify platform accounting |
| Broker connection and other team components | Full inventory not supplied | Verify additional counted components |

Keep one intended worker per role. Count stopped/older deployments if the platform still charges them. Four processors fit the ten-connector rule only if the full workspace total also fits; do not assume other team components are zero. The accepted spec's combined logical stages were split into these four physical deployments; reserve budget must cover that split.

## Fifth processing deployment (Phase 2, planned)

`road-qi-decisions` (`ROAD_QI_STAGE=decide`) reads matched positions and RQI (jobs are hardcoded in config) and writes route costs and alerts. It adds one deployment (five processors) and one topic (`job-decisions`, already created), which makes nine topics. See [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md) for the budget choice; nothing is created or deleted by the code.

## Six active topics

| Topic | Partitions | Purpose |
| --- | --- | --- |
| batch-ao_-positions | Verify actual count | Raw input |
| batch-ao_-positions-normalized | 2 | Current retained matching input |
| batch-ao_-positions-matched-scoring | 2 | Current matched positions and pass-builder input |
| batch-ao_-road-evidence-v2 | 1, confirmed by scoring logs | Combined passes, traffic and copied clocks |
| batch-ao_-rqi-segments | 2 | Final score updates for dashboard |
| batch-ao_-sim-control | Verify actual count | Source lifecycle/run status |

Unused current-pipeline topics: **positions-matched-v2** and **road-evidence** with the same batch-ao_- prefix. Earlier historical **positions-normalized-v2** and **positions-matched** may have been deleted; no current inventory proves either presence or absence. The pass output, scorer input and optional publisher evidence export currently use evidence-v2, not old road-evidence.

Latest screenshot listed seven topics before evidence-v2 creation; adding evidence-v2 implies eight if no other changes happened. If both older historical names also remain, the count could be ten. Count actual topics before creating anything; no extra topic is required for frontend, static geometry, traffic, passes, DLQ or checkpoints. Consumer groups do not add topics. Broker-owned internal resources are not ours to delete; confirm organizer quota accounting.

No deletion is authorized by this inventory alone. User previously declared test data disposable, but check all team bindings before cleanup and preserve current normalized/matched/evidence recovery inputs. Changing retention does not restore expired history. One-day retention reported for current normalized input; organizer changes on matched-scoring/evidence-v2 remain unconfirmed. See the topic guide for last-reported retention per stream.

The newer implementation also supports a multi-partition evidence topic by forcing every evidence writer onto partition zero and requiring other lanes unused. That compatibility does not add a topic and does not switch current bindings away from one-partition evidence-v2.

## Optional continuous simulator source

`road-qi-simulator` (`ROAD_QI_STAGE=simulate`) adds one deployed source alongside the five processing roles. It uses the existing positions, sim-control and road-evidence-v2 topics and requires one replica. Count all six deployments plus broker/team components against the actual workspace quota. The IDE process can be stopped after this source starts. See [SIMULATOR_RUNBOOK.md](SIMULATOR_RUNBOOK.md).
