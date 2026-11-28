# Connected Mobility Fleet Manager: Build Specification (handoff for coding agent)
 
Event: Condense x Bosch MPS "Configure 2026" hackathon. Rules v1.1.
Build window: Sat 28 Nov 2026 12:00 AM IST to Sun 29 Nov 2026 11:59 PM IST. Team of 3.
Status of this document: design decisions made so far, plus clearly marked open items. Nothing here has been implemented yet.
 
---
 
## 0. Instructions to the coding agent (read first)
 
1. Do NOT invent values. Anything marked `[TBD]` is a parameter the team has not defined. Implement it as a configuration parameter, never as a hard-coded constant.
2. Parameters marked `[TBD]` go into `config/params.yaml` with value `null`. Where you need a value to run locally, put a proposed value in `config/params.dev.yaml`, with every entry labelled `PROPOSED (not validated)`. The team will ratify them. Fail fast at startup if a required parameter is null and no dev profile is selected.
3. Values explicitly given by the team (section 5.1, 5.2) are fixed inputs, not guesses.
4. Platform unknown: the details of how Condense stages, connectors and transforms are authored were not available during design. Isolate all business logic as pure, platform-independent functions in a `core/` module with unit tests. Keep Condense-specific wiring in a thin `adapters/condense/` layer. Do not guess Condense APIs; leave clearly marked stubs and list them in `docs/OPEN_ITEMS.md`.
5. All generated data is synthetic. Never use real people's location histories.
6. Never put credentials, tokens or Kafka logins in code, config, logs or the repo. Use environment variables and a `.env.example` with no values.
7. Keep a running `docs/AI_USAGE.md` (tool used, what it produced, how it was checked). The rules require AI tool disclosure.
8. Commit often with real history. Never fabricate commit history. Applications left in draft on Condense for more than 3 hours are deleted, so pipeline definitions and code must live in the repo.
---
 
## 1. Product summary
 
Name (working): Connected Mobility Solution, a Fleet Manager.
 
Problem: Fleet and cargo routing ignores road surface quality. Poor roads cause delays, vehicle wear and cargo damage.
 
Core idea: Infer road quality from fleet speed behaviour, then use it to choose better routes and warn drivers.
 
Detection logic (given by the team):
 
- Highway or long stretch outside the city: vehicles normally cruise at 80 to 100 km/h. If they suddenly drop to 20 to 30 km/h over a 2 to 5 km stretch while traffic in that stretch is not dense, that indicates a bad road.
- Inside city limits: high traffic prevents 80 km/h in working hours. At off-peak times (for example 1 to 2 am, 5 to 6 am) vehicles do 60 to 80 km/h. Extract vehicle data in those windows. If vehicles slow down over a 1 to 2 km stretch despite low traffic density, that indicates a bad road.
- Combine this baseline with live streaming data during normal working hours (8 am to 10 pm) and suggest the better road.
- Enhance with predictive maintenance data to validate vehicle health degradation against road condition.
- Extension idea (not in scope): wearable metrics for driver wellness versus road and traffic condition.
User: fleet manager (web dashboard) and driver (mobile app). Domain: India. Mixed domains: fleet tracking, vehicle health, geofencing, logistics.
 
Note: details of the speed-analysis approach are still to be confirmed by the team (the project notes name a team member, Pujith, as the one to explain it). Treat section 5.2 as the current best statement and keep thresholds configurable.
 
---
 
## 2. Hard constraints from the Official Rules (v1.1)
 
| Topic | Constraint |
|---|---|
| Deadline | Submit by Sun 29 Nov 2026 11:59 PM IST. The time the form records counts. Resubmission allowed before deadline; latest complete submission counts. |
| Winners | By Wed 2 Dec. 48-hour corrections window after results. |
| Must run on Condense | Ingestion, processing, transformation and routing must run on Condense. Decorative connections or screenshots instead of a running pipeline are prohibited. |
| Real-time | Offline or batch-only solutions do not qualify. |
| Sandbox | Synthetic or licensed data only. Never control real vehicles or touch live infrastructure. |
| Build timing | Backend and pipeline must be built within the 48-hour window. Frontend may be reused if disclosed. Starting backend or pipeline earlier is prohibited. Using a prebuilt backend, or a renamed or lightly modified one, is prohibited. Treat the simulator the same way unless organizers say otherwise (ask in `#general-queries`). |
| Kafka | Shared Condense-managed cluster. All topics, consumer groups and other resources must start with the team prefix (example `byte-runners.gps-events`). Login cannot access anything outside the prefix. |
| Cluster usage | Hackathon use only. No sensitive data on the broker. No uptime or delivery guarantee. Do not run uncontrolled load tests, access other teams' topics or create unauthorized topics. Build retry, reconnect and error handling into Kafka clients. Organizers may throttle heavy workloads. |
| Limits | Max 10 connectors per workspace (more can mean disqualification). Usage limits for topics, partitions, message size, retention and throughput are published before kickoff; check them and record them in `docs/PLATFORM_LIMITS.md`. |
| Draft apps | Applications left in draft with no activity for more than 3 hours are deleted automatically and cannot be recovered. |
| Repo | Public by the deadline and public at least until winners are announced. Must contain a LICENSE (MIT, Apache-2.0, or another permissive license approved by organizers). Keep private during build if desired. Remove all secrets; revoke any key ever committed, since public history is published. |
| AI tools | Allowed. Disclose which tools, what they produced, how checked. Never paste event credentials, other teams' code or personal data into an AI tool. |
| Third-party code | List reused code, datasets, models and media with licenses. |
| Mentors/outside help | Disclose substantial outside help. |
| Teams | Locked at kickoff. Members can leave, no one can join. |
 
### 2.1 Judging weights (use for prioritisation)
 
| Criterion | Weight |
|---|---|
| Effective use of Condense (running pipelines, transforms, connectors, real-time behaviour) | 30% |
| Mobility relevance and impact | 25% |
| Technical completeness (working, reproducible, end-to-end) | 20% |
| Innovation and creativity | 15% |
| Presentation and clarity (demo, architecture, documentation, honest limitations) | 10% |
 
Ties: higher Condense score, then mobility, then technical completeness.
 
---
 
## 3. Scope and priority
 
Decision: the Condense-provided data simulators were judged inconsistent and not relevant to these use cases. The team will build its own simulator (section 8).
 
| Priority | # | Use case | Role |
|---|---|---|---|
| 1 | 1 | Road Quality Index (RQI) per segment | Core signal |
| 2 | 3 | Route cost function | Main user-facing output |
| 3 | 9 | Dynamic hazard geofences | Real-time alert and visual |
| 4 | 2 | Road-aware predictive maintenance | Validates road-quality thesis |
| 5 | 4 | Delivery SLA risk | Business-facing alert |
| Last | 12 | Idle and fuel waste | Good to have, build only after all above work |
 
Out of scope (next steps only): wearable driver wellness, EV range routing, EV battery thermal stress, tyre slow-leak detection, cargo exposure score, harsh driving score.
 
Build order: simulator and world config, then ingest and normalize, then segment match, RQI, hazard geofence, route cost, health join, SLA risk, dashboard, mobile alerts, then idle.
 
---
 
## 4. Reference data: sample payloads observed
 
These were the Condense sample payloads reviewed during design. Our own simulator should emit the same field names where practical, so the design stays close to the platform's expected style. The authoritative field inventory is in Appendix A.
 
Observed problems with the Condense samples (reason for building our own):
 
- Schema mismatch: `telematicsSimulator` uses epoch seconds, `location.lat/lon`, `speed`, `vehicleId`; the others use ISO timestamps, `latitude/longitude`, `speed_kmh`, `asset_id`.
- Tyre pressure scale differs: car-scale (about 31) versus heavy-vehicle scale (about 100 psi).
- Geography inconsistent: trucks near 11.88, 75.78; vans and EV near Bangalore (about 12.9, 77.6); `telematicsSimulator` at 59.38, 89.47.
- Truck speeds in samples are 9 to 24 km/h and `altitude_m` is constant (912.4), so there is no cruise-then-drop pattern and no ground truth.
- Vibration appears only in `vehicle_health`, not in `fleet_telemetry`.
- Wearable payload has no driver or vehicle key and no location.
- No road-segment geometry, traffic density or charging-station data.
---
 
## 5. Functional requirements and algorithms
 
All thresholds are config parameters (section 11). Algorithms below are the intended design; refine only with team agreement.
 
### 5.1 Fixed inputs from the team brief
 
| Item | Value |
|---|---|
| Highway cruising speed | 80 to 100 km/h |
| Highway slowdown signal | Drop to 20 to 30 km/h over a 2 to 5 km stretch, traffic not dense |
| City off-peak windows (examples) | 1 to 2 am, 5 to 6 am |
| City off-peak speed | 60 to 80 km/h |
| City slowdown signal | Slow-down despite low traffic over a 1 to 2 km stretch |
| Live-data window | 8 am to 10 pm |
| Timezone context | India (IST); store UTC, display IST |
 
### 5.2 Use case 1: Road Quality Index (RQI)
 
Input: normalized position events (`norm.events` with `event_type=position`), optional `segment_traffic`, optional health events for confirmation.
 
Stage A: Segment matching (`seg.matched`, keyed by `asset_id`)
- Map each position to the nearest segment in `ref.segments` within `match_tolerance_m` [TBD]. Use point-to-polyline distance (haversine) and a heading consistency check (`|heading - segment_bearing| <= heading_tolerance_deg` [TBD]).
- Use hysteresis: only switch segment after `k_switch` [TBD] consecutive points on the new one.
- Drop or flag events with poor GPS: `fix_type != "3d"`, `hdop > hdop_max` [TBD], `satellites_in_view < sat_min` [TBD], `gps_accuracy_m > acc_max` [TBD], `signal_quality < sq_min` [TBD].
- Output the event plus `segment_id`, `along_segment_m`, `match_quality`.
Stage B: Pass observation (`seg.pass_obs`, re-keyed by `segment_id`)
- Maintain per `(asset_id, segment_id)` session state. Emit one observation when the vehicle exits the segment, or after `pass_timeout_s` [TBD] of silence (emit `partial=true`).
- Observation fields: `asset_id`, `asset_class` (light or heavy), `segment_id`, `t_enter`, `t_exit`, `distance_m`, `median_speed_kmh`, `p10_speed_kmh`, `min_speed_kmh`, `speed_drop_ratio` (see below), `median_throttle_pct`, `median_rpm`, `heading_change_rate`, `altitude_delta_m`, `gps_good_fraction`, `n_samples`, `stop_detected`.
- Exclude samples at `speed_kmh == 0` with `ignition_on == true` from speed statistics and flag `stop_detected`. A stop is not a road-quality signal.
Stage C: RQI scoring (`rqi.segments`, keyed by `segment_id`)
- Baseline free-flow speed per `(segment_id, hour_bucket, asset_class)`: rolling high percentile (`baseline_percentile` [TBD]) of `median_speed_kmh` from passes during low-density periods. Off-peak windows per section 5.1 seed the baseline for city segments. Highway segments can use observed cruise (80 to 100 km/h) as baseline.
- `speed_drop_ratio = pass_median_speed / baseline_free_flow`.
- Density: `density = vehicle_count_in_window / length_km` from `segment_traffic` (preferred), or from distinct `asset_id` count in `density_window_s` [TBD]. "Low density" means `density <= density_low_max` [TBD].
- Candidate bad-road observation requires ALL of:
  1. Stretch length within range (highway 2 to 5 km, city 1 to 2 km; `min_stretch_km` and `max_stretch_km` per road type [TBD, seeded from section 5.1]).
  2. `speed_drop_ratio < ratio_poor` [TBD] (highway reference: from 80-100 down to 20-30).
  3. Low density.
  4. Not explained by a confounder (below).
- Confounder filters (an observation is discounted or rejected):
| Confounder | Rule |
|---|---|
| Curve or junction | `heading_change_rate > hcr_max` [TBD] |
| Climb or ghat | `altitude_delta_m / distance_m > grade_max` [TBD] with `median_throttle_pct >= throttle_high` [TBD] |
| Obstruction braking | Sudden drop with low throttle and low rpm and no sustained slow stretch |
| Stop (traffic signal, depot, delivery) | `stop_detected` or inside a stop zone |
| Bad GPS | `gps_good_fraction < gps_good_min` [TBD] |
| Heavy vs light vehicle | Compare only within `asset_class`; trucks are naturally slower |
| Single-vehicle noise | Require `>= n_min_vehicles` [TBD] distinct `asset_id`s within `window_s` [TBD] |
 
- Confirmation signal (optional, boosts confidence): `vibration` magnitude and tyre psi deltas from `vehicle_health` events joined by time window (`join_tolerance_s` [TBD]).
- Score: `RQI` in the range `[0, 100]`, higher is better. Template: `RQI = 100 - 100 * clamp(w_speed*S_speed + w_vib*S_vib + w_tyre*S_tyre, 0, 1)` where each `S_*` is normalized 0 to 1 and weights are `[TBD]`. If a signal is missing, renormalize the weights over the available signals and lower the confidence.
- Class: `good`, `degraded`, `poor` via `rqi_good_min` and `rqi_poor_max` [TBD].
- Confidence: function of distinct vehicles, number of passes, recency, signal agreement (speed and vibration agree). Formula `[TBD]`; expose all inputs in the output for debugging.
- Time decay: exponential, half-life `rqi_half_life_s` [TBD]. Auto-clear to `good` when `k_recover` [TBD] consecutive passes show `speed_drop_ratio >= ratio_good` [TBD].
- Cold start: with no baseline, publish `class=unknown` and `confidence=0`; never alarm on unknown.
- Emit on state change and periodically (heartbeat every `rqi_heartbeat_s` [TBD]).
### 5.3 Use case 9: Dynamic hazard geofences
 
- Trigger: `rqi.segments` goes to `poor` with `confidence >= conf_min` [TBD].
- Geofence = segment polyline buffered by `geofence_buffer_m` [TBD]. Lifecycle: `created`, `active`, `cleared` (on auto-clear).
- Alert a vehicle when its position and heading project into the geofence within `lookahead_m` [TBD] (or `lookahead_s` [TBD] at current speed).
- Alert dedupe: one alert per `(asset_id, geofence_id)` per approach; cooldown `alert_cooldown_s` [TBD]; hysteresis so alerts do not flap near thresholds.
- Output to `alerts` with `alert_type=hazard_ahead`.
- Only vehicles whose active route includes the segment (or all vehicles within lookahead, a team decision; see section 16).
### 5.4 Use case 3: Route cost function
 
- For a job, evaluate candidate routes (from world config, section 8.2) as ordered `segment_id` lists.
- Per segment: `expected_speed = recent_live_median(segment)` if fresh (age under `fresh_s` [TBD]) else `baseline_free_flow * quality_factor(class)` (`quality_factor` [TBD]).
- `ETA = sum(length_km / expected_speed) + dwell_s * remaining_stops`.
- `fuel_est = sum(time_on_segment * fuel_consumption_lph(asset_class))` using observed `fuel_consumption_lph` where available; otherwise `[TBD]` per class.
- `wear_cost = sum(length_km * wear_per_km(class_of_segment))` from the health join (5.5); if no data yet, use `wear_per_km_default` [TBD].
- `road_penalty = sum(length_km * roughness(class))`, scaled by cargo sensitivity: heavier or higher-priority loads change the weight (`priority_multiplier` [TBD]).
- `cost = w_eta*ETA + w_fuel*fuel_est + w_wear*wear_cost + w_rqi*road_penalty (+ w_sla*sla_penalty)`; all weights `[TBD]`.
- Output `route.costs`: ranked list with the full cost breakdown per route, `recommended_route_id`, `reason_summary`, `generated_at`.
- Recompute on RQI change for affected routes, and on a timer.
- Edge: if all routes unknown or stale, return the fastest by baseline and mark `confidence=low`.
### 5.5 Use case 2: Road-aware predictive maintenance
 
- Input: `vehicle_health` events (brake temps and pad wear, tyre psi, transmission temp, engine, coolant, oil, vibration, `diagnostic_trouble_codes`) joined to position and segment by `(asset_id, nearest timestamp within join_tolerance_s [TBD])`.
- Attribute deltas per km: `d(brake_pad_wear_front_pct)/km`, `d(brake_pad_wear_rear_pct)/km`, tyre psi drift (after ambient normalization where `ambient_temp_c` exists), `transmission_temp_c`, mean vibration. Aggregate per segment class (`good`, `degraded`, `poor`) to produce `wear_per_km`. This feeds route cost.
- Alerts (`alert_type=maintenance`): threshold rules on engine, coolant, oil, brake and transmission temperatures and on `diagnostic_trouble_codes` presence. All thresholds `[TBD]`.
- Reference scenario (from the sample `vehicle_health` event): `engine_temp_c` 125, `coolant_temp_c` 115, `brake_temp_front_c` 315.32, DTC `P0217`. Use it as the S4 demo trigger.
- Output topic `health.attributed` (per-segment attributed deltas) and alerts.
- Edge: pad wear is cumulative and monotonic. Treat decreases as a data error (or pad replacement, flag and reset baseline).
### 5.6 Use case 4: Delivery SLA risk
 
- Input: `delivery_job` events plus live position and `rqi`/`route.costs`.
- Fields used: `delivery_window_start`, `delivery_window_end`, `scheduled_delivery_time`, `current_stop_sequence`, `total_stops`, `planned_route_duration_min`, `planned_route_distance_km`, `delivery_priority`.
- `projected_arrival = now + sum(remaining segments length / expected_speed) + dwell_s * remaining_stops_before_target`.
- Risk levels: `on_track`, `at_risk` (`projected_arrival > window_end - sla_buffer_s` [TBD]), `late` (`projected_arrival > window_end`).
- Output: `alerts` with `alert_type=sla_risk`, with `delay_estimate_s` and a suggestion (switch route using route cost, or reorder stops as a stretch goal).
- Edge: job with window already passed; vehicle off-route; job completed (stop emitting); window crossing midnight.
### 5.7 Use case 12: Idle and fuel waste (build last)
 
- Idle: `speed_kmh == 0 && ignition_on == true` continuously for more than `idle_min_s` [TBD].
- Separate expected idle (at depot or a planned stop within dwell allowance `[TBD]`) from excess idle.
- Fuel waste estimate: `idle_duration * fuel_consumption_lph` where the field exists; otherwise `idle_fuel_rate_default` [TBD].
- Output: `alerts` with `alert_type=idle` and an idle summary per vehicle for the dashboard tile.
---
 
## 6. Architecture
 
Layers: Simulator, Kafka raw topics, Condense pipeline stages, output topics, API gateway, Web dashboard and Mobile app.
 
Diagram stages: sources (4 feeds), Ingest and normalize, Segment match, RQI scoring (#1), Health join (#2), then SLA risk (#4), Hazard geofence (#9), Route cost (#3), then output topics, then Web dashboard and Mobile driver app.
 
Dependencies: RQI feeds Hazard, Route cost and SLA. Health join feeds Route cost. Idle (#12) branches off the normalized events.
 
### 6.1 Topics (all must carry the team prefix `<team-prefix>.`)
 
| Topic | Key | Producer | Purpose |
|---|---|---|---|
| `raw.vehicle_position` | `asset_id` | Simulator | Position and drive signals |
| `raw.vehicle_health` | `asset_id` | Simulator | Health signals |
| `raw.delivery_job` | `asset_id` | Simulator | Delivery job state |
| `raw.segment_traffic` | `segment_id` | Simulator | Optional per-segment density |
| `ref.segments` | `segment_id` | Simulator (once) | Segment geometry, no `true_quality` |
| `sim.ground_truth` | `segment_id` | Simulator | True quality, validation only |
| `norm.events` | `asset_id` | Condense normalize stage | Unified schema, typed by `event_type` |
| `seg.matched` | `asset_id` | Condense segment-match stage | Position plus `segment_id` |
| `seg.pass_obs` | `segment_id` | Condense pass stage | Per-pass observations (re-keyed) |
| `rqi.segments` | `segment_id` | Condense RQI stage | Segment quality changelog |
| `health.attributed` | `segment_id` | Condense health join | Wear attributed to segment class |
| `route.costs` | `job_id` | Condense route stage | Ranked routes |
| `alerts` | `asset_id` | Condense alert stages | All alert types |
 
Check the published topic and partition limits. If limits are tight, merge `seg.matched` into `norm.events` and `health.attributed` into `rqi.segments`, in that order.
 
Why re-key: per-vehicle ordering needs `asset_id` keys; per-segment aggregation needs `segment_id` keys, so `seg.pass_obs` is a deliberate re-keyed topic.
 
### 6.2 Processing semantics
 
- At-least-once delivery is assumed. Every processor must be idempotent. Each event carries a deterministic `event_id` (hash of `asset_id`, `timestamp`, `event_type`) for dedupe.
- Event time, not processing time, drives windows. Allowed lateness `late_tolerance_s` [TBD]. Out-of-order events within tolerance are reordered; beyond it they are dropped and counted in a metric.
- Clock: events carry the simulator clock (section 8.4), not wall-clock, so accelerated and backfill runs work.
- Every stage logs counts: in, out, dropped (with reason). Expose them for the dashboard "pipeline health" view if time allows.
- Kafka clients: retry with exponential backoff, reconnect on broker drop, bounded buffers, graceful shutdown.
### 6.3 Condense constraints on the design
 
- At most 10 connectors. Plan the count up front (`docs/CONNECTOR_BUDGET.md`) before creating any.
- Stage names above are logical. Map them to Condense stage types once workspace access is available. Record the mapping in `docs/CONDENSE_MAPPING.md`.
- The pipeline must visibly run on Condense in the demo (ingestion, processing, transformation, routing).
---
 
## 7. Data contracts (PROPOSED, to be reviewed by the team)
 
Conventions: timestamps ISO-8601 UTC with `Z`; speed in km/h; distance in km unless suffixed `_m`; coordinates WGS84 decimal degrees; `schema_version` on every event; all topic payloads JSON.
 
### 7.1 Normalized event envelope (`norm.events`)
 
```json
{
  "schema_version": "1.0",
  "event_id": "<deterministic hash>",
  "event_type": "position | health | delivery_job | segment_traffic",
  "asset_id": "TRUCK_001",
  "asset_type": "heavy_vehicle | delivery_van",
  "asset_class": "heavy | light",
  "device_id": "TCU_001",
  "timestamp": "2026-11-28T05:55:14.485Z",
  "sim_run_id": "<string>",
  "payload": { }
}
```
 
### 7.2 Position payload (from the Condense `fleet_telemetry` and `vehicle_location` field sets)
 
```json
{
  "latitude": 12.969915, "longitude": 77.582978, "altitude_m": 906.2,
  "speed_kmh": 0, "heading_deg": 297.2,
  "engine_rpm": 876, "throttle_position_pct": 5,
  "ignition_on": true,
  "fuel_level_pct": 41.3, "fuel_consumption_lph": 5.58,
  "odometer_km": 100763.723, "trip_distance_km": 130.221,
  "gps_accuracy_m": 2.66, "satellites_in_view": 5, "hdop": 1.43,
  "fix_type": "3d", "signal_quality": 81
}
```
 
Note: `fuel_consumption_lph`, `engine_rpm`, `throttle_position_pct` are present in the truck `fleet_telemetry` sample but not in the van `vehicle_location` sample. The simulator must emit all of them for all vehicles, or the pipeline must tolerate absence (section 9).
 
### 7.3 Health payload (from the Condense `vehicle_health` sample)
 
```json
{
  "odometer_km": 185445.684,
  "engine": {"engine_rpm": 1767.23, "engine_load_pct": 66.35, "engine_temp_c": 125, "coolant_temp_c": 115, "oil_pressure_psi": 39.97, "oil_temp_c": 114.71, "oil_level_pct": 94.99},
  "cooling": {"coolant_level_pct": 90.18},
  "intake": {"intake_air_temp_c": 36.67, "intake_manifold_pressure_kpa": 157.91},
  "electrical": {"battery_voltage": 13.33, "alternator_voltage": 13.55},
  "transmission": {"transmission_temp_c": 127.86},
  "brakes": {"brake_temp_front_c": 315.32, "brake_temp_rear_c": 30, "brake_pad_wear_front_pct": 25.29, "brake_pad_wear_rear_pct": 20.23},
  "tyres": {"front_left_psi": 98.18, "front_right_psi": 93.6, "rear_left_psi": 98.21, "rear_right_psi": 96.63},
  "vibration": {"x": 13.58, "y": 6.43, "z": 18.54},
  "diagnostic_trouble_codes": ["P0217"],
  "ambient_temp_c": 31.5
}
```
 
`ambient_temp_c` is in the truck `fleet_telemetry` sample, not in the `vehicle_health` sample. Decide where the simulator emits it (recommended: in health).
 
### 7.4 Delivery job payload (from the Condense `delivery_telemetry` sample, plus proposed additions)
 
```json
{
  "driver_id": "DRV_407", "delivery_job_id": "JOB_9920", "route_id": "ROUTE_102", "shipment_id": "SHIP_55020",
  "shipment": {"package_count": 11, "total_weight_kg": 175.33, "package_volume_m3": 5.03, "delivery_priority": "standard"},
  "route": {"planned_route_distance_km": 82.5, "planned_route_duration_min": 202, "current_stop_sequence": 2, "total_stops": 12,
            "scheduled_delivery_time": "...", "delivery_window_start": "...", "delivery_window_end": "..."},
  "next_stop": {"latitude": 0.0, "longitude": 0.0},
  "remaining_distance_km": 0.0
}
```
 
`next_stop` and `remaining_distance_km` are PROPOSED additions (not in the samples). The route should also carry the ordered `segment_ids` or reference a route in the world config.
 
### 7.5 Segment traffic (PROPOSED)
 
```json
{"segment_id": "SEG_001", "timestamp": "...", "vehicle_count": 0, "avg_speed_kmh": 0.0}
```
 
### 7.6 Reference segment (`ref.segments`, PROPOSED)
 
```json
{
  "segment_id": "SEG_001", "road_type": "highway | arterial | city", "length_km": 3.2,
  "polyline": [[lat, lon], [lat, lon]], "bearing_deg": 0,
  "speed_limit_kmh": null, "gradient_pct": 0, "curvature": null,
  "traffic_profile_id": "TP_HWY", "in_city": false
}
```
 
`true_quality` must NOT appear here.
 
### 7.7 Segment pass observation (`seg.pass_obs`, PROPOSED)
 
Fields as listed in section 5.2 Stage B.
 
### 7.8 RQI record (`rqi.segments`, PROPOSED)
 
```json
{
  "segment_id": "SEG_001", "timestamp": "...",
  "rqi": null, "class": "good | degraded | poor | unknown",
  "confidence": null,
  "evidence": {"n_vehicles": 0, "n_passes": 0, "speed_drop_ratio": null, "baseline_kmh": null, "density": null, "vibration_confirmed": null},
  "state_change": "none | to_poor | to_degraded | cleared",
  "algo_version": "..."
}
```
 
### 7.9 Route cost (`route.costs`, PROPOSED)
 
```json
{
  "job_id": "JOB_9920", "asset_id": "VAN_021", "generated_at": "...",
  "recommended_route_id": "R_B",
  "routes": [{"route_id": "R_A", "total_cost": null, "eta_min": null, "fuel_est": null, "wear_cost": null, "road_penalty": null, "min_segment_class": "poor", "confidence": null}],
  "reason_summary": "..."
}
```
 
### 7.10 Alert (`alerts`, PROPOSED)
 
```json
{
  "alert_id": "<uuid>", "alert_type": "hazard_ahead | sla_risk | maintenance | idle",
  "severity": "info | warning | critical", "asset_id": "TRUCK_001", "timestamp": "...",
  "context": {"segment_id": null, "geofence_id": null, "job_id": null, "dtc": null, "delay_estimate_s": null, "metric": null},
  "message": "...", "status": "open | cleared"
}
```
 
### 7.11 Ground truth (`sim.ground_truth`, PROPOSED)
 
```json
{"segment_id": "SEG_001", "true_quality": "poor", "scenario_id": "S1", "timestamp": "...", "active": true}
```
 
Used only by the validation harness and the demo's "truth vs detected" view. The pipeline must never read it.
 
---
 
## 8. Simulator specification
 
Principle: the simulator owns a ground-truth road world. All vehicle signals are derived from it. This gives known answers to detect and lets the team measure detection accuracy.
 
### 8.1 Components
 
World config loader, vehicle engine, job generator, optional traffic feed, clock controller, Kafka publisher (retry and reconnect), ground-truth emitter, scenario runner.
 
### 8.2 World config (static file, `sim/world.json`)
 
- Segments: fields as in 7.6 plus `true_quality` (`good | degraded | poor`) and optional time-bound quality changes.
- Routes: 2 to 3 candidate routes per origin-destination pair, each an ordered list of `segment_id`s. At least one pair must have a shorter route that includes a poor segment and a longer detour with good segments (scenario S5).
- Stops and depots with coordinates. Time windows per job.
- Traffic profiles: density by hour per profile `[TBD]`.
- Geography: use one area for all vehicles. The Condense samples place vans and the EV near Bangalore; use a consistent area for everything. If real road geometry is wanted (for example OpenStreetMap), verify the licence satisfies the rules' "synthetic or licensed data" requirement and record it as third-party data.
- Fleet composition: number of trucks and vans `[TBD]`, limited by platform throughput limits.
### 8.3 Behaviour model
 
| Signal | Rule | Parameters |
|---|---|---|
| Speed | `target = free_flow(road_type, hour, asset_class) * traffic_factor(density) * quality_factor(true_quality) + noise` | Highway free-flow 80 to 100 km/h; poor-road drop to 20 to 30 km/h over a 2 to 5 km stretch; city off-peak 60 to 80 km/h with a drop over 1 to 2 km (all from the team brief). Degraded factor, noise sigma, density profiles `[TBD]`. |
| Throttle and RPM | Derived from speed error and gradient | Poor road: low-to-moderate throttle with reduced speed. Climb: high throttle with low speed (confounder case). |
| Heading | Follows segment geometry | Curves reduce speed via `curvature`. |
| Altitude | Interpolated along gradient | `[TBD]` |
| GPS quality | Random noise plus injected bad fixes | Bad-fix rate `[TBD]` (tests the `hdop`/`satellites_in_view` filters). |
| Vibration | `base + k * speed * quality_multiplier` | `k` and multipliers `[TBD]`. Recommended to emit in position events as well, for a simpler join (section 16). |
| Brake pad wear, tyre psi, transmission temp | Accumulate per km, scaled up on poor segments | Wear multipliers `[TBD]`. Heavy-vehicle psi about 100; light-vehicle psi car-scale. |
| Thermal and DTC | Scenario-triggered | e.g. DTC `P0217` with high engine, coolant and front-brake temperatures. Trigger conditions `[TBD]`. |
| Delivery progress | Advances through stops; slow segments delay arrival | Window width, stop dwell `[TBD]`. |
| Idle | `speed_kmh = 0` with `ignition_on = true` at depots and stops | Idle fuel rate `[TBD]`. |
 
### 8.4 Clock and run modes
 
| Mode | Use |
|---|---|
| Real-time | Final demo (must show real-time behaviour) |
| Accelerated (factor `[TBD]`) | Development, showing a day cycle quickly |
| Backfill | Pre-loading off-peak history for baselines. Throttle it: uncontrolled load tests on the shared cluster are prohibited. |
 
All events carry the simulated clock as `timestamp`. Emit rate per vehicle `[TBD]`, with 1 Hz as the working assumption (the samples show about 1 s spacing), subject to platform limits.
 
### 8.5 Scenarios
 
| ID | Scenario | Proves |
|---|---|---|
| S1 | Highway: cruise, then a 2 to 5 km slow stretch at low traffic | #1 detection |
| S2 | City: off-peak baseline, then working hours on the same segments | #1 baseline-to-live logic |
| S3 | False-positive set: climb, sharp curve, congestion, bad GPS, signal stop | Confounder filters |
| S4 | Truck on poor segments, rising brake and tyre stress, then a DTC | #2 |
| S5 | Route A (short, poor) vs route B (detour, good) | #3, #9 |
| S6 | Van delayed by a poor segment, missing its window | #4 |
| S7 | Vehicles idling at depot with ignition on | #12 (last) |
 
Each scenario is a config file plus a deterministic seed so runs are repeatable.
 
### 8.6 Simulator requirements
 
- Deterministic given a seed.
- Configurable via CLI and env: topic prefix, bootstrap servers, credentials (env only), mode, speed factor, scenario list, fleet size.
- Publishes `ref.segments` once on start (and on demand).
- Emits `sim.ground_truth` on every true-quality change.
- Graceful shutdown, reconnect with backoff, rate limiting, dry-run mode that writes JSON lines to a file instead of Kafka (for tests and the README reproduction).
- README section: how to run it, how it generates the demo.
---
 
## 9. Edge case register
 
| # | Case | Required handling |
|---|---|---|
| 1 | Duplicate events | Dedupe by `event_id` |
| 2 | Out-of-order or late events | Event-time windows with `late_tolerance_s`; count and drop beyond |
| 3 | Missing optional fields (for example `fuel_consumption_lph`, `engine_rpm`, `throttle_position_pct`, `ambient_temp_c`) | Tolerate; use defaults only when flagged; lower confidence |
| 4 | Schema version mismatch | Validate `schema_version`; route invalid events to a dead-letter topic (count topics against limits) or log and drop |
| 5 | Unit or scale mismatch (tyre psi car vs heavy; epoch vs ISO time; `speed` vs `speed_kmh`) | Normalize stage converts to canonical units; reject impossible values |
| 6 | Bad GPS fix | Filter on `fix_type`, `hdop`, `satellites_in_view`, `gps_accuracy_m`, `signal_quality` |
| 7 | GPS jitter near segment boundaries | Hysteresis (`k_switch`) in matching |
| 8 | Vehicle stopped (signal, depot, delivery) | `stop_detected`; excluded from speed statistics |
| 9 | Climb or ghat | Gradient and throttle filter |
| 10 | Curves and junctions | Heading change rate filter |
| 11 | Sudden braking for an obstruction | Require a sustained slow stretch, not a spike |
| 12 | Heavy vs light vehicle speed difference | Baseline per `asset_class` |
| 13 | Single vehicle only | Require `n_min_vehicles`; otherwise confidence stays low |
| 14 | Low fleet density (few simulated vehicles) | Use the `segment_traffic` feed or document the limitation |
| 15 | Cold start, no baseline | `class=unknown`, no alarms |
| 16 | Baseline contamination (a persistent bad road becomes "normal") | Baseline from low-density periods, percentile-based; keep a long-window reference `[TBD]` |
| 17 | Recovery after repair or clearance | Auto-clear after `k_recover` good passes; time decay |
| 18 | Alert flapping | Hysteresis, cooldown, dedupe per `(asset_id, geofence_id)` |
| 19 | Off-route vehicle | Detect via match failure; SLA and route stages fall back to nearest route or flag |
| 20 | U-turn or reverse | Heading consistency check rejects wrong-direction matches |
| 21 | Job completed or window passed | Stop emitting SLA alerts; mark closed |
| 22 | Time windows across midnight; IST vs UTC | Store UTC; compute off-peak windows in IST |
| 23 | Pad wear decreases (replacement or error) | Flag, reset baseline, do not attribute negative wear |
| 24 | Clock skew between simulator instances | Single clock controller; log skew |
| 25 | Kafka broker drop | Retry, reconnect, bounded buffer, resume from committed offset |
| 26 | Cluster throttling or shared-cluster instability | Backoff; keep rates low; document limits |
| 27 | Poison message or unparsable JSON | Dead-letter or drop with a metric; never crash a stage |
| 28 | Draft app auto-deletion on Condense | Keep all pipeline definitions in the repo |
| 29 | Connector budget exceeded | Plan the count; do not exceed 10 |
| 30 | Secrets accidentally committed | Pre-commit secret scan; revoke and rotate if ever committed |
| 31 | Conflicting evidence (speed says poor, vibration says fine) | Lower confidence, class `degraded` at most, expose evidence |
| 32 | Partial passes (vehicle leaves mid-segment, signal lost) | Emit `partial=true`, weight less |
 
---
 
## 10. UI specification
 
### 10.1 Web dashboard (fleet manager)
 
Data access: browser needs a small backend-for-frontend (BFF) that consumes `rqi.segments`, `alerts`, `route.costs`, `norm.events` (positions), `health.attributed`, and serves them as REST plus SSE or WebSocket. The method by which Condense can expose data to an app (connector, HTTP sink) is an open item (section 16). Browsers must never receive Kafka credentials.
 
Layout (in order):
1. Header: app name, live indicator, last event time.
2. Metric tiles: vehicles live, poor segments, deliveries at risk, maintenance alerts, and a dashed "Idle report" tile (last).
3. Map: schematic or tile map; road segments coloured and pattern-coded by class (good: solid, degraded: dashed, poor: dotted; never colour alone); vehicle markers; hazard geofences as dashed outlines; depot and drop markers; route overlays for A and B.
4. Route options panel for the selected job: each route with ETA, RQI summary, wear cost, window fit; the recommended route highlighted with a badge.
5. Live alerts feed (hazard, SLA, maintenance), newest first, with severity.
6. Vehicle detail (for example `TRUCK_001`): brake pad wear front/rear, brake temp, km on poor road, wear per km on poor vs good road, DTCs.
7. Optional: "truth vs detected" panel using `sim.ground_truth` (demo only, clearly labelled as simulator truth).
8. Optional: pipeline health (events in/out per stage).
Every number is live from the pipeline. No hard-coded demo figures. If data is missing, show an explicit empty or "no data" state.
 
### 10.2 Mobile driver app
 
Two screens: (1) "Bad road ahead" notification with segment and distance; (2) recommended route for the current job with ETA and delivery window. Offline or stale-data state shown explicitly.
 
### 10.3 UI non-functional requirements
 
Accessible colour and pattern pairing; responsive; light and dark modes; timezone display in IST; reconnect on stream drop; no secrets in the client.
 
---
 
## 11. Parameter register (config/params.yaml)
 
All values below are `[TBD]` unless a source is given. Group by stage.
 
| Group | Parameters |
|---|---|
| Matching | `match_tolerance_m`, `heading_tolerance_deg`, `k_switch`, `hdop_max`, `sat_min`, `acc_max`, `sq_min`, `gps_good_min` |
| Pass | `pass_timeout_s`, stop definition (speed 0 and `ignition_on`), `late_tolerance_s` |
| Baseline | `baseline_percentile`, off-peak windows (given: 1 to 2 am, 5 to 6 am; extend per segment), `hour_bucket` size |
| Detection | `ratio_poor`, `ratio_good`, `min_stretch_km` and `max_stretch_km` per road type (seeded: highway 2 to 5, city 1 to 2), `density_low_max`, `density_window_s`, `n_min_vehicles`, `window_s` |
| Confounders | `hcr_max`, `grade_max`, `throttle_high` |
| Scoring | `w_speed`, `w_vib`, `w_tyre`, `rqi_good_min`, `rqi_poor_max`, confidence formula, `rqi_half_life_s`, `k_recover`, `rqi_heartbeat_s`, `join_tolerance_s` |
| Geofence | `conf_min`, `geofence_buffer_m`, `lookahead_m` or `lookahead_s`, `alert_cooldown_s` |
| Route | `w_eta`, `w_fuel`, `w_wear`, `w_rqi`, `w_sla`, `quality_factor` per class, `priority_multiplier`, `wear_per_km_default`, `fresh_s`, `dwell_s` |
| SLA | `sla_buffer_s` |
| Maintenance | Thresholds for engine, coolant, oil, brake, transmission temperatures; DTC handling |
| Idle | `idle_min_s`, dwell allowance, `idle_fuel_rate_default` |
| Simulator | Fleet size, emit rate, noise sigmas, traffic profiles, degraded `quality_factor`, bad-fix rate, vibration `k`, wear multipliers, speed-up factor |
| Platform | Topic, partition, message-size, retention and throughput limits (from organizers) |
 
---
 
## 12. Repository layout and technology
 
Repo must be public at submission with a permissive LICENSE (MIT or Apache-2.0).
 
```
/README.md                  setup, dependencies, config variables (no secrets), data generator, how to reproduce the demo
/LICENSE
/config/params.yaml         all [TBD] parameters (null until ratified)
/config/params.dev.yaml     PROPOSED dev values, labelled
/core/                      pure, platform-independent logic + unit tests
/adapters/condense/         thin Condense wiring (stubs until platform specifics are known)
/pipeline/                  exported Condense pipeline definitions and mapping notes
/sim/                       world.json, scenarios/, simulator code, dry-run output
/api/                       BFF for the dashboard (REST + SSE or WebSocket)
/web/                       dashboard
/mobile/                    driver app
/tests/                     unit, scenario and end-to-end validation
/docs/                      ARCHITECTURE.md, AI_USAGE.md, OPEN_ITEMS.md, PLATFORM_LIMITS.md, CONNECTOR_BUDGET.md, CONDENSE_MAPPING.md, DECLARATIONS.md
/.env.example               variable names only
```
 
Technology: not fixed. The team has skills in Java, data analytics, frontend, mobile and DevOps. Pick the language for `core/` and the simulator based on what Condense stages can run (open item). Keep `core/` portable. State the chosen stack and reasons in `docs/ARCHITECTURE.md`.
 
Declarations file (`docs/DECLARATIONS.md`) must list: reused frontend code, third-party libraries and licenses, datasets and media, AI tools used and outputs, outside help received, which parts are simulated.
 
---
 
## 13. Testing and acceptance
 
### 13.1 Unit tests (in `core/`)
 
Segment matching (boundaries, hysteresis, wrong direction), pass aggregation (stop exclusion, partial passes), baseline calculation, drop-ratio, each confounder filter, RQI scoring and renormalization with missing signals, decay and auto-clear, geofence creation and dedupe, route cost ranking with weight changes, health attribution (including negative wear), SLA projection, idle detection.
 
### 13.2 Scenario tests
 
| Scenario | Expected result (numeric tolerances `[TBD]`) |
|---|---|
| S1 | Poor segment detected and class `poor`; hazard alert issued; clears after recovery |
| S2 | Baseline learned from off-peak; the same segment flagged during working hours only if the drop persists |
| S3 | No `poor` classification caused only by climb, curve, congestion, signal stop or bad GPS |
| S4 | Wear per km higher on poor class than good; maintenance alert fires on the DTC scenario |
| S5 | Route B recommended; changing weights can flip the choice |
| S6 | `at_risk` then `late` alert for the delayed van |
| S7 | Idle alert and idle summary |
 
### 13.3 Validation harness
 
Replay a scenario run, compare `rqi.segments` against `sim.ground_truth`, and report per-segment detection latency, false positive rate and false negative rate. Target values `[TBD]` (ask the team). Output goes to `docs/VALIDATION.md`. This also supports the "honest limitations" part of the presentation score.
 
### 13.4 End-to-end
 
Simulator to Kafka to Condense to alerts to dashboard, running live for at least the demo scenario, with all stages observable.
 
---
 
## 14. Build plan (time is short: build window closes Sun 29 Nov 11:59 PM IST)
 
1. World config and segment-based speed model for S1.
2. Kafka publisher on `raw.vehicle_position`, `ref.segments`, `sim.ground_truth`; dry-run mode.
3. Clock controller and S2.
4. Condense: ingest and normalize, segment match, pass observation, RQI (use case 1).
5. Hazard geofence alerts (use case 9) and a first dashboard view of the map and alerts.
6. `vehicle_health` simulation and health join (use case 2), S4.
7. `delivery_job` simulation, route cost (use case 3), SLA risk (use case 4), S5 and S6.
8. S3 noise injection and tests.
9. Mobile app screens.
10. Idle report (use case 12), S7, only if time remains.
11. Demo video, README, diagram, declarations, public repo check, submission.
Given the deadline, build a thin end-to-end slice (steps 1 to 5) first, then widen.
 
---
 
## 15. Submission checklist (rules section 10 and 11)
 
Submitted by the team leader through the official Google Form pinned in `#announcements` (posting in Discord is not a submission). Must include:
 
1. Team ID, team name, final members, leader contact.
2. Project title, short description, target user, mobility problem solved.
3. Link to the Condense pipeline, or clear secure instructions for judge access. No passwords in the form.
4. Architecture diagram: data sources, Kafka or queue, Condense stages, outputs, app and external services.
5. Demo video, up to 5 minutes, on a link judges can open. It should show the mobility scenario, input events, the Condense pipeline running, transformed output and what the user sees, and say which parts are simulated.
6. Public GitHub repository URL and the full commit SHA to be judged (later commits are ignored).
7. README with setup steps, dependencies, configuration variables (no secret values), the data generator and how to reproduce the demo.
8. Write-up: problem, solution, how Condense is used, tech stack, challenges, limitations, next steps.
9. Declarations: reused code and assets, licenses, AI tools, outside help.
10. Optional: link to the live app.
Pre-submit checks: remove secrets and revoke any committed key; LICENSE present; repo opens in a private browser window; video, pipeline and diagram links open for someone outside the team. Resubmission is allowed before the deadline. The video and repo are both required and cannot substitute for each other.
 
Optional social posts (hashtag #Configure26; tag Zeliot on LinkedIn (RealZeliot) and Condense on Instagram (@condense.io)) never affect judging.
 
---
 
## 16. Open decisions and unknowns
 
| # | Item | Needed by | Note |
|---|---|---|---|
| 1 | Final thresholds and weights (section 11) | Before RQI and route cost can be validated | Team to provide, including confirmation of the speed-analysis approach |
| 2 | How Condense stages, connectors and transforms are authored; supported languages | Before writing `adapters/condense/` | Ask in `#condense-help` or check `#hackathon-resources` |
| 3 | Platform limits (topics, partitions, message size, retention, throughput) | Before fixing fleet size, event rate, topic count | Published by organizers before kickoff |
| 4 | How the dashboard receives data from Condense (HTTP sink, WebSocket, Kafka consumer in a BFF) | Before building `api/` | Never expose Kafka credentials to the browser |
| 5 | Whether the simulator counts as "backend" under the build-window rule | Immediately | Ask organizers in `#general-queries` |
| 6 | Traffic density source: add `segment_traffic` feed or derive from fleet counts | Before RQI | Recommended: add the feed (low fleet density is otherwise thin); declare it as simulated |
| 7 | Vibration in position events vs only in health events | Before simulator schema freeze | Recommended: in position events too (simpler); keeps health join for wear |
| 8 | Geofence audience: only vehicles whose route includes the segment, or all vehicles within lookahead | Before geofence stage | Team decision |
| 9 | Mapping and geometry source (synthetic grid, or OpenStreetMap and its licence) | Before world config | Licence must satisfy "synthetic or licensed data" |
| 10 | Fleet size and emit rate | After limits known | Working assumption 1 Hz per vehicle |
| 11 | Detection accuracy targets | Before validation | Used in `docs/VALIDATION.md` |
| 12 | Dead-letter topic or drop for invalid events | Topic budget | Counts against topic limits |
| 13 | Whether SLA stretch goal "reorder stops" is built | After core works | Optional |
| 14 | Technology stack for `core/` and simulator | Immediately | Choose by what Condense can run |
 
---
 
## Appendix A: field inventory from the reviewed samples
 
Source A: `fleet_telemetry` (TRUCK_001, Tata Signa 4825, about 1 s spacing)
`schema_version, event_type, asset_id, asset_type (heavy_vehicle), device_id, make_model, timestamp (ISO), speed_kmh, heading_deg, altitude_m, engine_rpm, engine_temp_c, coolant_temp_c, throttle_position_pct, fuel_level_pct, fuel_consumption_lph, odometer_km, trip_distance_km, ignition_on, battery_voltage, ambient_temp_c, tyre_pressure_front_psi, tyre_pressure_rear_psi, gps{latitude, longitude, accuracy_m}`
Observed: speeds 8.76 to 24.2 km/h; `altitude_m` 912.4 constant; area about 11.88, 75.78.
 
Source B: `vehicle_location` (VAN_011, delivery_van)
`schema_version, event_type, asset_id, asset_type, device_id, timestamp, latitude, longitude, altitude_m, speed_kmh, heading_deg, gps_accuracy_m, satellites_in_view, hdop, fix_type, signal_quality, ignition_on, odometer_km`
Area about 12.97, 77.58.
 
Source C: `delivery_telemetry` (VAN_021)
`schema_version, event_type, asset_id, asset_type, device_id, driver_id, timestamp, delivery_job_id, route_id, shipment_id, shipment{package_count, total_weight_kg, package_volume_m3, delivery_priority}, route{planned_route_distance_km, planned_route_duration_min, current_stop_sequence, total_stops, scheduled_delivery_time, delivery_window_start, delivery_window_end}, vehicle{speed_kmh, odometer_km, ignition_on}, location{latitude, longitude, heading_deg}`
 
Source D: `vehicle_health` (TRUCK_001)
As in section 7.3, including `diagnostic_trouble_codes: ["P0217"]`.
 
Source E (not used): `ev_battery_telemetry` (EV_041), `telematicsSimulator` (vehicleId, epoch timestamp, `location.lat/lon`, `speed`, `rpm`, `fuelLevel`, `engineTemp`, `tirePressure{frontLeft, frontRight, rearLeft, rearRight}`, `ignition`), wearable payload (`deviceId`, `heartRate`, `bloodPressure`, `spo2`, `bodyTemperature`, `steps`, `sleepPhase`).
 
## Appendix B: normalization mapping (for any Condense-provided or legacy feed that is ingested)
 
| Source field | Canonical field |
|---|---|
| `vehicleId` | `asset_id` |
| `timestamp` (epoch s) | `timestamp` (ISO UTC) |
| `location.lat`, `location.lon` | `latitude`, `longitude` |
| `speed` | `speed_kmh` (confirm the unit before converting) |
| `rpm` | `engine_rpm` |
| `fuelLevel` | `fuel_level_pct` |
| `engineTemp` | `engine_temp_c` |
| `tirePressure.*` | per-wheel psi (record scale: car vs heavy) |
| `gps.latitude`, `gps.longitude`, `gps.accuracy_m` | `latitude`, `longitude`, `gps_accuracy_m` |
| `vehicle.speed_kmh`, `location.latitude` (delivery sample) | `speed_kmh`, `latitude` |
| `asset_type` | derive `asset_class` (`heavy_vehicle` to `heavy`, `delivery_van` to `light`) |
 
With our own simulator emitting one consistent schema, this mapping is only needed if any non-simulator feed is ingested; the normalize stage should still exist so the pipeline demonstrates real transformation on Condense.
 
