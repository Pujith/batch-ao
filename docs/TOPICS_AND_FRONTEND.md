# Kafka topics and frontend data guide

Updated 29 November 2026 (IST). This is the **current topic/binding reference**, replacing older topic examples in historical logs. It reflects the configurations agreed with Pujith and supplied live worker logs, not a fresh broker inventory. Names include the exact assigned prefix `batch-ao_`. No topic creation/deletion is performed by this documentation update.

## Frontend data streams

| UI feature | Backend consumes | What it supplies |
| --- | --- | --- |
| Road colours, RQI cards, confidence, support and explanations | **`batch-ao_-rqi-segments`** | Final processed `rqi_segment` decisions; latest revision per run/segment/direction |
| Moving vehicle markers, speed, heading, matched road/progress | **`batch-ao_-positions-matched-scoring`** | `matched_position`, including original normalized position and matched/unmatched diagnostics |
| Routes, delivery deadlines and delay alerts | **`batch-ao_-job-decisions`** | `route_costs` / `alert`, latest revision per run/job |
| Static road lines and segment names | **Repository `config/reference-segments.dev.json` plus `config/route-network.dev.json`** | Directed synthetic road geometry and lengths; no Kafka topic or quality labels required |

Use `batch-ao_-road-evidence-v2` only for an optional pass/traffic diagnostics view. Raw input and simulation clock topics are not road-score feeds. The decision worker publishes route costs and delivery SLA alerts. Hazard, health-attribution and charging-station inference remain outside the live pipeline.

The **backend/BFF reads Kafka**, materializes these outputs and serves JSON/streaming updates to the browser. Never connect the browser directly to Kafka or embed Kafka credentials in frontend code, build-time Vite variables or downloadable config. The BFF may project/dedupe/display outputs; pass aggregation and RQI calculation stay inside Condense. The repository provides a BFF in `api/` (REST and Server-Sent Events, Kafka mode reads road scores, matched positions and `job-decisions` when `KAFKA_DECISIONS_TOPIC` is set) and the apps in `web/` and `mobile/`; see [FRONTEND.md](FRONTEND.md). The Vite dashboard and API deploy as separate public services. The current Kafka API runs as a single process on Render with in-memory projections; durable storage remains future work. See [FRONTEND_DEPLOYMENT_HANDOFF.md](FRONTEND_DEPLOYMENT_HANDOFF.md).

## Active topic inventory (seven streams including decisions below)

| Exact topic | Used now? | Writer | Reader | Event type / Kafka key | Purpose and UI relevance |
| --- | --- | --- | --- | --- | --- |
| `batch-ao_-positions` | **Yes** | Hosted simulator, IDE publisher or manual Publish Message | Normalizer (`normalize`) | `position` / `asset_id` | Raw GPS/telematics input. Publish test positions here. Not processed RQI and not the preferred dashboard source. |
| `batch-ao_-positions-normalized` | **Yes** | Current normalizer | `road-qi-matcher` | `position` with normalized schema / `asset_id` | Validated positions, speed_mps, source provenance; retained recovery input for matching. Optional fallback vehicle view; no segment match or score. |
| `batch-ao_-positions-matched-scoring` | **Yes** | `road-qi-matcher` | `road-qi-passes`; optional dashboard BFF | `matched_position` / `asset_id` | Current matched/unmatched vehicle stream. **Use for vehicle map markers**, speed and road assignment. Retained recovery input for pass builder. |
| `batch-ao_-road-evidence-v2` | **Yes** | `road-qi-passes` AND evidence-enabled simulator | `road-qi-scorer`; optional diagnostic BFF | MIXED: `pass_observation` / `segment_id`, `segment_traffic` / `segment_id`, `sim_control` / `sim_run_id` | Pass-level observations plus explicit traffic and copied clocks. **Filter by event_type**. Recovery input for scorer; not a per-message final road score. |
| `batch-ao_-rqi-segments` | **Yes** | `road-qi-scorer` (`rqi` role) | Dashboard BFF / manual inspector | `rqi_segment` / `segment_id` | **Use for final road classes, score, confidence, support and freshness.** Many updates/revisions per segment; do not count each as another road. |
| `batch-ao_-sim-control` | **Yes: source lifecycle** | Simulator | Optional run selector/operational inspector | `sim_control` / `sim_run_id` | Started/running/ended/paused scenario time. Scorer consumes copies on **evidence-v2**, not this separate topic directly. Ended is source delivery completion, not downstream completion. |

Important: normalized events still have `event_type=position`, **not** `normalized_position`; that name identifies the validation schema. Event type and Kafka topic are different concepts.

## Phase 2 topic: delivery decisions (`job-decisions` exists; jobs are bundled, no jobs topic)

| Exact topic | Writer | Reader | Event type / key | Purpose |
| --- | --- | --- | --- | --- |
| `batch-ao_-job-decisions` | `road-qi-decisions` | BFF and hosted source (`KAFKA_DECISIONS_TOPIC`, separate consumer labels) | `route_costs` and `alert` / job_id | Ranked routes with unit-labelled values, SLA status, delivery alerts |

The `decide` stage reads `matched-scoring` and `rqi-segments` and takes its four synthetic jobs from `config/jobs.four-trucks.dev.json`, so no jobs topic exists. The BFF reads `job-decisions` for delivery views. The hosted simulator also consumes it with a dedicated consumer label to select the fourth truck’s detour. Projection key `(sim_run_id, job_id)` with the greatest `revision` (revisions derive from the scenario clock, never compare across runs); alerts upsert by `payload.alert_id` and only `status=open` is shown. A `route_costs` whose `payload.job.status` is `completed` is the final outcome: no routes, SLA status says on time or late. Schemas: `schemas/delivery_job.json`, `schemas/route_costs.json`, `schemas/alert.json`; samples in `fixtures/valid`. Deployment and behaviour: [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md).

## Topics not used by the current pipeline

These names occurred during testing. No current worker binding below points to them. They can contain plausible but old outputs; the frontend must not mix them into the live stream.

| Topic | Current status | Historical purpose / existence evidence |
| --- | --- | --- |
| `batch-ao_-positions-matched-v2` | **Unused by current pipeline** | Previous matching output, including initial manual proof; visible in latest supplied topic screenshot. Superseded by matched-scoring. |
| `batch-ao_-road-evidence` | **Unused by current pipeline** | Initial two-partition evidence topic. Replaced by evidence-v2 with one partition; visible in supplied screenshot before evidence-v2 creation. Current code supports either layout, but actual current bindings use evidence-v2. |
| `batch-ao_-positions-normalized-v2` | **Historical, not current input** | Earlier normalized recovery topic; user had reported one-day retention. Latest screenshot omitted it; it may already have been deleted. Do not select it just because it has `v2`. |
| `batch-ao_-positions-matched` | **Historical, not current output** | Original matching test topic; latest screenshot omitted it. Existence now unverified. |

Unused is a pipeline status, **not a deletion instruction**. Check all team consumers/retention decisions before deleting. No raw/control `v2` topic is required. Literal `batch-ao-road-evidence-v2` (without underscore) was typed once in conversation but does not match the configured assigned prefix; use the exact configured `batch-ao_-road-evidence-v2` above.

Latest screenshot listed seven topics before evidence-v2 was created; adding that topic implies eight if none were removed/added afterward: six active plus matched-v2 and old road-evidence. The two older historical names may or may not still exist. Treat ten as the user-reported planning ceiling and count actual topics before adding any. No new topic is needed for the frontend itself; The seventh active name is `job-decisions`; with the two unused names the earlier inventory totals nine. The rerouting upgrade reuses these topics. Consumer groups are not topics. The saved rules separately confirm at most ten connectors.

## Current worker and publisher bindings

| Deployment/role | Input | Output | Group base |
| --- | --- | --- | --- |
| New normalizer (`normalize`; display name has changed during publishing) | positions | positions-normalized | `batch-ao_-normalizer-v1` (last provided value; verify actual deployment) |
| `road-qi-matcher` / `match` | positions-normalized | positions-matched-scoring | `batch-ao_-matcher-v1` |
| `road-qi-passes` / `passes` | positions-matched-scoring | road-evidence-v2 | `batch-ao_-passes-v1` |
| `road-qi-scorer` / `rqi` | road-evidence-v2 | rqi-segments | `batch-ao_-rqi-v1` |

Topic cells in this compact table omit the common **`batch-ao_-`** prefix only; the exact full names are in the inventory. Both scoring workers use `ROAD_QI_SCORING_PROFILE=proposed-dev`. Worker display names do not choose behavior. Matcher/pass/scorer append a configuration fingerprint to their group bases; never reuse those groups for the dashboard.

IDE publisher settings: `KAFKA_INPUT_TOPIC=batch-ao_-positions`, `KAFKA_CONTROL_TOPIC=batch-ao_-sim-control`, **`KAFKA_EVIDENCE_TOPIC=batch-ao_-road-evidence-v2`**. The last variable enables explicit traffic evidence and clock copies; it belongs in the publisher terminal and is not a worker environment declaration. Without traffic, the scorer correctly remains unknown for that run.

Changing environment **declarations** in Condense requires application draft -> start IDE -> add/import fields -> save -> publish new version; only then are fields available at deployment. Guided scoring version is 0.0.7, but exact source SHA for each live image is not independently established. Existing declaration filenames still include `road-qi-rqi-variables.json`; that template is for the worker now named **road-qi-scorer**.

Hosted source `road-qi-simulator` uses `ROAD_QI_STAGE=simulate`, writes the raw/control/evidence streams and reads job-decisions with consumer label `batch-ao_-simulator-v1`. KAFKA_DECISIONS_TOPIC is therefore used by both the backend and source, with independent consumers. Full source declaration and speedup settings are in [SIMULATOR_RUNBOOK.md](SIMULATOR_RUNBOOK.md).

## Exact JSON fields for UI implementation

### Road cards and coloured segments: rqi-segments

Event type `rqi_segment`. Segment identity and revision are at the **top level**; score/evidence are inside **payload**.

| UI value | JSON path | Handling |
| --- | --- | --- |
| Simulation/run | `sim_run_id` | Keep runs isolated; offer explicit run selection |
| Road/direction | `segment_id`, `direction_id`, `geometry_version` | Join to reference geometry using all three |
| Update identity | `event_id`, `revision` | Same segment/run reuses stable ID; use greatest revision, discard exact repeats |
| RQI | `payload.rqi` | Nullable number 0–100; higher = lower proposed penalty. Show unknown as unknown, not zero |
| Road class | `payload.class` | `unknown`, `good`, `degraded`, `poor`; also use text/patterns, not colour alone |
| Confidence | `payload.confidence`, `payload.confidence_kind`, `payload.confidence_reason` | Heuristic 0–1, **not calibrated probability**; label accordingly |
| Vehicle/pass support | `payload.evidence.n_vehicles`, `payload.evidence.n_passes` | Independent vehicles are what establish support; pass count can differ |
| Slowdown/reference | `payload.evidence.speed_drop_ratio`, `payload.evidence.baseline_kmh` | Ratio compares moving speed with prior journey reference; null means unavailable |
| Traffic | `payload.evidence.density_vehicles_per_km`, `payload.evidence.traffic_source` | Density in vehicles/km; null is unknown. Feed is synthetic closed-world upper bound |
| Coverage/quality | `payload.evidence.coverage`, `payload.evidence.match_quality`, `payload.evidence.signal_completeness` | Fractions, not physical roughness measurements |
| Evidence timestamp | `payload.last_evidence_at` | Does not change just because a display refreshes |
| Freshness/expiry | `payload.freshness`, `payload.expires_at` | Enforce expiry even if no new Kafka message arrives |
| Publication timestamp | `payload.generated_at`, top-level `processed_at` | Operational publication; distinct from scenario event_time |
| Previous supported value | `payload.last_observed_rqi`, `payload.last_observed_class` | Historical display only; do not present stale value as current |
| Explanation | `payload.reasons`, `payload.score_terms`, `payload.available_weights`, `payload.pass_ids` | Missing vibration/tyre terms remain null and zero available weight |

Upsert projection key: **`(sim_run_id, segment_id, direction_id)`**, with greatest `revision` and compatible geometry. Revisions start independently per run; never compare revisions across runs. Outputs are at least once. Same revision/ID with differing operational stamps is not a new assessment. Unexpected materially conflicting content deserves a diagnostic, not an extra vote.

Age using the selected run's scenario clock during an accelerated demo; show wall-clock operational age separately. The frontend/BFF must honor expires_at even with no new scores, but must not compare scenario timestamps blindly to a different clock. For a real-time source use current UTC. After expiry display current class unknown/stale and RQI unavailable while optionally retaining last-observed history. Do not recompute scoring outside Condense. There is no server-side RQI heartbeat while source is paused; explicit source controls drive reevaluation.

The live scorer logs now confirm HW_SLOW **poor**, HW_RECOVERY **good**, HW_APPROACH **unknown**. The user supplied the full live HW_SLOW revision 17 JSON with poor/RQI 0, three vehicles and heuristic confidence about 0.163. `fixtures/valid/rqi_segment.json` is a **locally generated example**, not a fetched live record. A score of zero represents maximum proposed speed penalty, not a measured physical road roughness index.

### Vehicle markers: positions-matched-scoring

Event type `matched_position`.

| UI value | JSON path |
| --- | --- |
| Vehicle/run/trip | `asset_id`, `sim_run_id`, `trip_id` |
| Observation time | `event_time` (top level) |
| Position | `source_position.latitude`, `source_position.longitude` |
| Speed | `source_position.speed_kmh`, `source_position.speed_mps` (m/s present on current normalized chain; optional in offline matched examples) |
| Heading | `source_position.heading_deg` (nullable) |
| Matched road | `payload.segment_id`, `payload.direction_id`, `payload.geometry_version` |
| Match result | `payload.match_status`, `payload.match_quality`, `payload.reasons` |
| Progress/distance | `payload.along_segment_m`, `payload.distance_to_road_m` |
| GPS diagnostics | `payload.gps_quality_status`, `payload.gps_checks_performed` |

Here segment identity is in **payload**, unlike top-level identity in RQI events. For unmatched events segment/progress can be null: show the raw synthetic marker with unmatched status, never snap it to a made-up road. Project latest vehicle state per `(sim_run_id, asset_id, trip_id)` by event_time; dedupe stable event IDs. Kafka offsets are per partition, not a global vehicle-time sequence.

### Optional diagnostic view: road-evidence-v2

This is a mixed stream. Inspect `event_type` before decoding.

| Event type | Useful fields |
| --- | --- |
| `pass_observation` | Top-level run/asset/trip/segment/direction and `revision`; payload `pass_id`, `enter_time`, `exit_time`, `moving_median_speed_kmh`, `moving_p10_speed_kmh`, `moving_min_speed_kmh`, `journey_reference_speed_kmh`, `reference_valid`, `speed_drop_ratio`, `moving_distance_m`, `covered_fraction`, `elapsed_time_s`, `moving_time_s`, `stopped_time_s`, `stop_detected`, `partial`, `reasons` |
| `segment_traffic` | Top-level run/segment/direction; payload `interval_start`, `interval_end`, `vehicle_count`, `density_vehicles_per_km`, `density_reason` |
| `sim_control` | Top-level run; payload `scenario_now`, `sequence`, `mode`, `lifecycle`, `allowed_lateness_s`, `finalization_delay_s` |

Pass upsert key: `(sim_run_id, payload.pass_id)`, greatest revision. Do not reconstruct journey references or reaggregate RQI from this stream in the frontend. Traffic is explicitly labelled `synthetic_closed_world_upper_bound_not_real_traffic`; no real external traffic inference is implied.

For normalized fallback vehicle views, read latitude/longitude/speed from **payload**, not source_position. Raw events have the same payload location but lack normalized speed_mps/provenance guarantees.

## Geometry and samples

- Map geometry: [reference-segments.dev.json](../config/reference-segments.dev.json). Each record has top-level segment/direction and `payload.geometry_version`, `payload.polyline`, `payload.length_km` and connected directed endpoints. Polyline points are **[latitude, longitude]**. Leaflet coordinates use that order; GeoJSON must be converted to **[longitude, latitude]**.
- [RQI schema](../schemas/rqi_segment.json) and [RQI example](../fixtures/valid/rqi_segment.json).
- [Matched schema](../schemas/matched_position.json) and [matched example](../fixtures/valid/matched_position.json).
- [Pass schema](../schemas/pass_observation.json) and [pass example](../fixtures/valid/pass_observation.json).
- [Traffic schema](../schemas/segment_traffic.json) and [clock schema](../schemas/sim_control.json).

Do not use sim ground_truth or true_quality to colour roads as if inferred. Only the live processed RQI stream supplies inferred class; synthetic geometry is safe to serve as a static asset.

## Reading from Kafka / inspection

Use a dedicated backend group base such as **`batch-ao_-dashboard-v1`** (chosen label, not a pre-existing required group). Separate concurrently running backend instances in one group share partitions; they are not independent copies of the entire stream. Consume all partitions of RQI/matched output. A BFF should fan out its materialized view to browsers rather than start one Kafka consumer per browser.

For a first empty projection, read retained records from the beginning, isolate runs and upsert latest versions before serving a snapshot, then continue live. Store projection and consumed offsets coherently, or rebuild from retained history after a backend restart; resuming at committed offsets with an empty cache loses the earlier visible state. This read-side replay does not recompute Condense inference. Output topics must retain enough data for the intended UI rebuild window; absent records cannot be restored by changing a consumer group.

For manual Broker -> Messaging -> Batch fetch use a separate prefix-valid group such as `batch-ao_-inspect`; topic, each partition, its first available offset, count 10 and String decoding. The group name is chosen by the reader, not discovered from the topic. Never reuse a worker's fingerprinted group. First/Last offset labels in this portal can be inclusive: First=Last=0 with Size=1 is one record. Preview Logs numeric control is total displayed lines; 1000 revealed full history in the user's test. Live subscription only proves new output visibility if subscribed before a fresh confirmed publish.

## Partition and retention status

| Active topic | Partitions (last evidence/config) | Retention status |
| --- | --- | --- |
| positions | Actual count not independently rechecked | Last reported default 30 minutes; publisher delivery/retries do not make this an archive |
| positions-normalized | 2 from matcher logs | User reports 1 day; required retained matching history |
| positions-matched-scoring | 2 from pass logs | Last broad report was 30 minutes; 1 day requested, not confirmed afterward |
| job-decisions | 1 from the decision-stage setup | Verify effective retention for live views and feedback |
| road-evidence-v2 | **1** from pass/scorer logs | New topic retention not independently confirmed; do not assume old topic's organizer override transferred. 1 day requested/required for demo recovery window |
| rqi-segments | 2 from scorer logs | Last reported default 30 minutes; 1 day recommended for UI history/rebuild |
| sim-control | Actual count not independently rechecked | Last reported default 30 minutes |

Short-lived operation is currently proven, not retention-independent recovery. Pass/scorer/matcher fail closed if required history has expired. Current evidence-v2 works with one partition. Code pushed later also supports a two-partition evidence topic by pinning all evidence writers to partition 0; this does not change which topic is currently used. Do not redirect the frontend or workers to old road-evidence just because that compatibility fix exists.

## Current proof and remaining work

User logs establish a live finite 1,108-position normalization/matching run, matching restart replay of 1,110 inputs without republishing, nine additional pass observations on the scoring run, and live HW_SLOW poor/HW_RECOVERY good/approach unknown outputs. RQI role also reconstructed its first nine evidence records with zero republished output. Latest pass total=18 includes nine earlier observations; scorer received=25/published=51 after that replay reflects updates/clock reevaluations, not 51 independent road assessments.

User fetched the full HW_SLOW revision 17 payload with poor/RQI 0, three supporting vehicles and confidence about 0.163. Original delivery decisions are live, and Render Kafka ingestion is independently checked. The recommendation-driven fourth-truck diversion passed offline end-to-end tests and awaits live rollout. Still open are long-running load/rebalance/crash proof, production checkpoints/outbox, full confounders/timeouts/watermarks/late revisions, stretches, hazards and health inference. Keep UI labels explicit: synthetic scenario, proposed speed-only scoring, heuristic confidence, and unknown/stale evidence.

## Route-change demonstration

The hosted source reads job-decisions using KAFKA_DECISIONS_TOPIC and its dedicated KAFKA_CONSUMER_GROUP. It accepts a fresh same-run JOB_9924 recommendation for R_B before emitting detour GPS. Vehicle markers continue to come from positions-matched-scoring. Look for DETOUR_1/2/3 in payload.segment_id for TRUCK_004. The decision worker then updates payload.job.planned_route_id to R_B and records movement-confirmed adoption in payload.reason_summary. Completed snapshots have empty route lists and the final delivery outcome.

Matching/scoring use the connected config/reference-segments.rerouting.dev.json; the BFF already renders equivalent detour geometry from route-network.dev.json. Do not colour the detour good without sufficient evidence. No additional Kafka topic or browser Kafka connection is required. Use the live frontend view and the new run; ?demo=1 returns separate API fixtures.
