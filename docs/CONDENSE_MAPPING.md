# Current Condense pipeline mapping — 29 November 2026

Authoritative topic and frontend reference: [TOPICS_AND_FRONTEND.md](TOPICS_AND_FRONTEND.md). Earlier normalized-v2/matched-v2 and road-evidence bindings are historical, not the current flow.

| Role / deployment | Input | Output | Key / behavior |
| --- | --- | --- | --- |
| IDE simulator | Synthetic scenario | `batch-ao_-positions` | asset_id, raw position |
| Normalizer / new road-qi deployment | `batch-ao_-positions` | `batch-ao_-positions-normalized` | asset_id; normalized event_type remains position |
| road-qi-matcher / match | `batch-ao_-positions-normalized` | `batch-ao_-positions-matched-scoring` | asset_id; matched_position with source_position and match diagnostics |
| road-qi-passes / passes | `batch-ao_-positions-matched-scoring` | `batch-ao_-road-evidence-v2` | segment_id; pass_observation, nine new passes on verified scoring run |
| IDE simulator evidence export | Explicit synthetic traffic and scenario clocks | `batch-ao_-road-evidence-v2` | segment_id for segment_traffic; sim_run_id for sim_control |
| IDE simulator lifecycle | Scenario clock | `batch-ao_-sim-control` | sim_run_id; lifecycle source stream; scorer reads copied controls on evidence instead |
| road-qi-scorer / rqi | `batch-ao_-road-evidence-v2` | `batch-ao_-rqi-segments` | segment_id; revisioned road scores, live poor/unknown/good outputs confirmed |
| IDE simulator job export (Phase 2, planned) | Synthetic delivery jobs (`KAFKA_JOBS_TOPIC`) | `batch-ao_-delivery-jobs` (new, not created) | asset_id; `delivery_job` with window, stops and candidate routes; heartbeats every 60 scenario seconds |
| road-qi-decisions / decide (Phase 2, planned, not deployed) | `batch-ao_-positions-matched-scoring` + `batch-ao_-rqi-segments` + `batch-ao_-delivery-jobs` | `batch-ao_-job-decisions` (new, not created) | job_id; `route_costs` and `alert`; rebuilds state from retained input, publishes nothing for history, no offset commits. [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md) |
| Dashboard BFF (`api/`, implemented) | rqi-segments + positions-matched-scoring (+ job-decisions when `KAFKA_DECISIONS_TOPIC` is set) | REST and SSE for `web/` and `mobile/` | Read-side projection only; in memory, single instance, no offset commits; no inference or Kafka secrets in the browser |
| Static reference | `config/route-network.dev.json` | Route-only detour roads for the map | Not seen by the matcher; no vehicle drives them, so no quality evidence |
| Static reference | `config/reference-segments.dev.json` | Static map geometry | No Kafka topic; versioned, truth-free directed polylines |

Scoring uses profile proposed-dev, one replica per deployed role and currently a one-partition evidence-v2 topic. Input-history reconstruction is bounded to 100,000 records per partition; preserve required offset-zero history and fixed layout. Latest repository routing also supports multi-partition evidence topics with all writers pinned to partition zero and nonzero lanes checked empty. Local state is not a production checkpoint/outbox or exactly-once guarantee.

User logs now confirm finite live publishing, normalizer/matcher outputs, basic matcher restart recovery, pass generation and RQI classifications. The BFF has read live RQI and matched records and the dashboard displayed them (observed once); a complete RQI JSON was not fetched in the broker UI. The Phase 2 stage and its topics are not yet live. Full watermarks, broad confounders, late revisions, production checkpoints, hazards/routes/health stages remain future work.
