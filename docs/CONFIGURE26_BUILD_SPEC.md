# Connected Mobility Fleet Manager: Build Specification (handoff for coding agent)
 
Event: Condense x Bosch MPS "Configure 2026" hackathon. Rules v1.1.
Build window: Sat 28 Nov 2026 12:00 AM IST to Sun 29 Nov 2026 11:59 PM IST. Team of 3.
Status of this document: design decisions made so far, plus clearly marked open items. Nothing here has been implemented yet.

Revision — 28 November 2026: applies the requested review corrections to journey baselines (finding 1), confidence ageing/recovery (5), route/fuel units (6), connector deployment planning (9), and all ten implementation corrections listed by the team. These revised algorithms and contracts supersede conflicting earlier wording. Other review findings are outside this revision; remaining `[TBD]` values and workspace capabilities still require resolution.
 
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
- Match against directed road segments using point-to-polyline distance in metres (local metric projection or geodesic segment projection). Haversine gives point-to-point distance; do not use it alone as a point-to-polyline algorithm. Enforce `match_tolerance_m` [TBD]. Compare heading with the local tangent at the projected position, not one bearing for the entire polyline: `angle_diff_deg = abs(((heading_deg - tangent_deg + 180) % 360) - 180)`. Accept if within `heading_tolerance_deg` [TBD].
- Use connected directed geometry, previous segment, along-road progress and hysteresis (`k_switch` [TBD]). Do not require enough points to dwell on every short segment: permit topology-consistent skipped segments, marking their coverage unknown rather than inventing observations. At near-zero speed, GPS heading may be unavailable/unreliable; use route continuity and lower match confidence.
- GPS quality fields are optional. Apply `fix_type`, `hdop`, satellite, accuracy and signal-quality thresholds only to present, valid fields. Missing fields are not failed checks: emit `gps_quality_status=unknown|partial|known`, the checks performed and reasons. Reject unusable coordinates and explicit failures; otherwise lower confidence for missing evidence and require a unique plausible geometric match. Ambiguous parallel-road/overpass matches remain unmatched; never select one merely because optional quality fields are absent.
- Output the event plus `segment_id`, `direction_id`, `along_segment_m`, local tangent, `match_quality`, quality status and reasons. `gradient_pct = 100 * altitude_delta_m / distance_m`; compare only with thresholds expressed in percent and do not estimate grade when distance or altitude quality is insufficient.

Stage B: Pass observation (`seg.pass_obs`, re-keyed by `segment_id`)
- Maintain sessions per `(sim_run_id, asset_id, trip_id, segment_id, direction_id, traversal_sequence)`. Assign one `pass_id` on entry. Emit on exit or timeout with `partial=true`; revisions of an observation reuse its pass ID and increase `revision`, so downstream counts replace rather than accumulate corrections.
- Keep travel and stop evidence separate. A stop requires speed at/below `stop_speed_max_kmh` continuously for `stop_min_s` [both TBD], rather than exact equality to zero. Record ignition separately; engine-off stationary samples are not moving samples either.
- Compute `moving_median_speed_kmh`, moving p10/min, `elapsed_time_s`, `moving_time_s`, `stopped_time_s`, `distance_m`, `covered_fraction`, `elapsed_mean_speed_kmh = 3.6 * distance_m / elapsed_time_s`, `stop_detected`, `stop_zone_overlap` and `n_moving_samples`. Exclude stationary samples from moving-speed statistics, but preserve elapsed time for ETA/traffic analysis. A stop does not invalidate the entire pass: exclude the stop zone from road inference and assess sufficiently supported moving portions. Insufficient moving evidence yields unknown.
- Retain `asset_class`, enter/exit times, median throttle/RPM, heading-change rate, altitude change, GPS evidence and partial status. Stop handling, timeouts and late revisions follow sections 6.2 and 7.12.
- The asset-keyed journey/pass processor owns the candidate-excluding reference described in Stage C. Freeze it at entry and carry `journey_reference_speed_kmh`, reference coverage/time/source and validity on the pass before re-keying. Segment aggregation consumes this snapshot; it must not reconstruct a vehicle journey from segment-partitioned inputs.

Stage C: Baseline and localized slowdown evidence
- Primary detection baseline is each vehicle's robust moving speed over preceding, comparable road portions in the same journey, outside the candidate segment and stop zones. Use a distance/time-bounded lookback (`baseline_lookback_m`, `baseline_lookback_s` [TBD]), matched road class, direction context and known speed-limit compatibility. Exclude unreliable/confounded samples and previously flagged stretches. Require `baseline_min_samples` and `baseline_min_distance_m` [TBD]. Highway cruise values in 5.1 are scenario inputs, not a substitute for an observed baseline.
- Freeze a baseline snapshot on candidate entry; score the pass before updating journey context. Never update that candidate's reference from its own reduced speeds. Later comparable recovery can corroborate a local slowdown but is not required before the first provisional output. Do not use future samples in a live decision.
- `speed_drop_ratio = moving_median_speed_kmh / journey_reference_speed_kmh` when the reference is positive and supported. Without a comparable journey reference, record unknown; do not classify a persistently slow segment as good merely because all of its own historical passes were slow. A historical peer reference may be proposed only with provenance and confidence rules; no silent road-type speed default.
- Separately maintain a time-specific segment traffic-speed baseline for ETA and traffic context. It does not establish surface quality and is not the denominator for road-condition inference. Persist supported off-peak road evidence across hour buckets into daytime route comparison, retaining observation time and confidence; daytime congestion alone neither confirms nor clears it.
- Density: `density = vehicle_count_in_window / length_km` from `segment_traffic` (preferred), or from distinct `asset_id` count in `density_window_s` [TBD]. "Low density" means `density <= density_low_max` [TBD].
- Assess candidate evidence on directed atomic segments sized for sampling and GPS resolution (`analysis_segment_target_m`, `min_observed_distance_m`, `min_moving_samples` [TBD]). A supported observation needs a drop below `ratio_poor` [TBD], low density, adequate covered moving distance/duration and no sufficient alternative explanation. The 2–5 km highway and 1–2 km city stretches in 5.1 remain demo examples, not hard minimum/maximum exclusion gates.
- Merge adjacent, connected, same-direction candidate segments into a stretch using `merge_gap_max_m` and `merge_gap_max_s` [TBD], compatible evidence times and provenance. Preserve atomic assessments and unknown gaps. A long stretch can span many segments; a short supported stretch must not be discarded merely for falling outside example lengths. Issue stable `stretch_id` plus revision/member segment IDs; geometry changes supersede the prior version rather than producing duplicate hazards.

Confounder filters (discount or reject the affected evidence, retaining reasons):

| Confounder | Rule |
|---|---|
| Curve or junction | Local heading-change rate above `hcr_max` [TBD], checked against geometry; missing heading is unknown, not a pass |
| Climb or ghat | Reliable `gradient_pct > grade_max_pct` [TBD] with `median_throttle_pct >= throttle_high` [TBD]; missing throttle/altitude means filter evidence unavailable |
| Obstruction braking | Sudden drop with low throttle/RPM and no sustained supported moving portion |
| Stop (signal, depot, delivery) | Separate stop time/zone from supported moving portions; do not reject the complete traversal solely on `stop_detected` |
| Bad GPS | Insufficient supported moving samples or `gps_good_fraction < gps_good_min` [TBD], reporting missing checks distinctly |
| Heavy vs light vehicle | Keep vehicle-class comparisons separate and use the vehicle's own comparable journey context |
| Single-vehicle noise | Require `>= n_min_vehicles` [TBD] distinct `asset_id`s within `window_s` [TBD]; pass revisions never count as additional vehicles |

Stage D: RQI score, confidence and lifecycle (`rqi.segments`, keyed by `segment_id`)
- Optional confirmation remains vibration and tyre-pressure deltas from time-aligned health observations (5.5). Each signal must have explicit units, class-specific references and a validity flag.
- Define nonnegative normalized penalties, all clamped to `[0,1]`:
  - `S_speed = clamp((ratio_good - speed_drop_ratio) / (ratio_good - ratio_poor), 0, 1)`, with `0 <= ratio_poor < ratio_good`. Missing reference/moving data makes it unavailable, not zero. Aggregate eligible pass penalties with explicit confidence/coverage weights; require multi-vehicle support before emitting a non-unknown class.
  - `vibration_metric_mps2` is the RMS of calibrated, gravity-removed vertical acceleration over the supported moving portion, or an upstream metric with the same documented semantics. A raw x/y/z snapshot or unknown units does not satisfy it. Normalize within configured vehicle-class and speed bands: `S_vib = clamp((vibration_metric_mps2 - vib_reference_mps2) / (vib_poor_mps2 - vib_reference_mps2), 0, 1)`. References, banding and minimum sample coverage are [TBD]; require `vib_poor > vib_reference`.
  - `tyre_drop_psi_per_km = max(0, pressure_start_normalized_psi - pressure_end_normalized_psi) / observed_distance_km`, per wheel, aggregated with a configured rule [TBD]. Require a sufficiently long aligned interval, same wheel and class, stated pressure normalization and valid distance. `S_tyre = clamp((tyre_drop_psi_per_km - tyre_reference_psi_per_km) / (tyre_poor_psi_per_km - tyre_reference_psi_per_km), 0, 1)`. Reference values and minimum distance are [TBD]; unavailable normalization/interval means unavailable signal. This is a configured confirmation heuristic, not a calibrated physical roughness measurement.
- `RQI = 100 * (1 - sum(w_i * S_i for available i) / sum(w_i for available i))`. Weights must be finite and nonnegative. A zero available-weight sum yields `rqi=null`, class unknown; never divide by zero. Missing signals lower evidence completeness/confidence, never become assumed healthy zeros. Required supported speed evidence cannot be replaced by health-only scoring. Publish normalized terms, weights actually used, input validity and score version.
- Class thresholds `rqi_poor_max < rqi_good_min` [TBD] separate poor/degraded/good only when evidence is sufficient and fresh. Confidence combines support, coverage, match quality, signal availability/agreement and recency; formula remains [TBD], with inputs exposed. A heuristic confidence is not a calibrated probability.
- Confidence ages as `confidence_now = confidence_at_last_evidence * 2 ** (-evidence_age_s / rqi_half_life_s)`; heartbeat messages do not reset evidence time. Do not decay numeric RQI towards either 0 or 100. When age exceeds `evidence_max_age_s` or confidence falls below `evidence_conf_min` [TBD], publish `class=unknown`, `freshness=stale`, `rqi=null`, preserving `last_observed_class`, `last_observed_rqi` and `last_evidence_at`.
- Clear to good only after `k_recover` eligible complete recovery passes with `speed_drop_ratio >= ratio_good`, adequate independent vehicles, comparable baseline and low-traffic evidence, no confounder and no contradictory recent confirmation. Poor evidence resets the sequence; stale/unknown observations do not advance it. Absence of observations is not recovery. Retain a separate hazard state of `stale` rather than `cleared` when evidence expires.
- Cold start: unsupported journey reference or segment support produces `class=unknown`, `confidence=0`; never infer good from no evidence. Emit on state change and heartbeat `rqi_heartbeat_s` [TBD], with separate evidence time and publication time.

### 5.3 Use case 9: Dynamic hazard geofences

- Trigger: fresh `rqi.segments` evidence becomes poor with `confidence >= conf_min` [TBD]. Geofence geometry is a visual buffer of the directed segment/stretch, not the sole alert decision.
- Identify hazards by stable `geofence_id`, `hazard_episode_id`, geometry version, member segments/directions, `last_evidence_at` and `expires_at`. Lifecycle: `created`, `active`, `stale`, `cleared`, `superseded`. Clear only on recovery in 5.2; expiry makes it stale, not repaired. Publish lifecycle changes downstream.
- Alert eligibility requires a confidently matched vehicle whose remaining directed active route contains the hazard ahead. Compute `distance_to_hazard_m` along the connected route from current progress, not straight-line distance. Require it within `lookahead_m` [TBD], or calculate route travel time within `lookahead_s` [TBD] using positive supported speeds. Do not use a radius/heading test to cross service roads, opposing lanes or flyovers.
- Without an active route, topology-constrained projection may provide a lower-confidence advisory only when there is a unique plausible path. Otherwise withhold a hazard-ahead alert and expose route uncertainty on the map.
- Dedupe per `(sim_run_id, asset_id, trip_id, hazard_episode_id, approach_id)`; apply cooldown and hysteresis. Geometry revisions do not create new approaches. Rearm only after the vehicle passes/leaves the approach and later genuinely re-enters, or a new hazard episode starts.
- Emit `alert_type=hazard_ahead` with route distance, direction, evidence freshness and episode/version. A stale hazard may remain visible as stale historical evidence; it must not silently remain a fresh alert or become cleared.

### 5.4 Use case 3: Route cost function

- Evaluate candidate routes as ordered directed segment lists. Start at current vehicle progress: only the remaining portion of the current segment and downstream segments count. Exclude already traversed distance and completed dwell. Preserve vehicle-access constraints and connected route continuity.
- Use a fresh comparable live moving/traversal-speed estimate when available. Otherwise use a documented historical observed segment speed, already inclusive of its observed road effects. Only if neither exists, a positive configured free-flow prior and one `quality_factor(class)` [TBD] may be used, flagged as an assumption. Never multiply an already road-affected observed speed by a second quality factor. Stop delays belong either in the effective speed or explicit delay, not both.
- Zero live speed is a stopped/blocked state, not a divisor: use separately modelled supported delay and positive fallback speed, or mark ETA unavailable/route blocked. Missing/stale inputs without an approved positive fallback yield unavailable ETA. Do not silently clamp to an arbitrary epsilon.
- `segment_travel_time_s = 3600 * remaining_length_km / expected_speed_kmh`; `ETA_s = sum(segment_travel_time_s + explicit_segment_delay_s) + sum(remaining_dwell_s)`. For target-stop SLA, include only dwell before that target, including any uncompleted dwell at the current stop. `eta_min = ETA_s / 60` is a display conversion only.
- `fuel_est_l = sum(fuel_rate_lph * segment_travel_time_s / 3600) + sum(idle_rate_lph * explicit_wait_or_dwell_s / 3600)`. Use vehicle/class-matched observed rates or flagged configured defaults [TBD]. Avoid counting the same idle interval twice. Missing rates make fuel unavailable rather than free.
- `wear_est = sum(remaining_length_km * wear_per_km(class))`, using section 5.5 or flagged defaults. State the physical unit; do not call it currency until an explicit configured `wear_currency_per_unit` converts it to `wear_cost_currency`.
- `road_penalty_km = sum(remaining_length_km * roughness(class))`; roughness mapping and unknown-road treatment are [TBD]. Publish unknown distance separately, never assign unknown a good-road score.
- Separate `delivery_priority` (urgency) from `cargo_sensitivity` (fragility/comfort). `cargo_sensitivity_multiplier` scales the road penalty; `urgency_multiplier` scales ETA/SLA terms. Load/vehicle constraints remain separate inputs. Do not infer fragility from priority or total weight.
- For a dimensionless ranking, divide each metric by a positive configured fixed reference scale: `cost = w_eta*(ETA_s/eta_scale_s)*urgency_multiplier + w_fuel*(fuel_est_l/fuel_scale_l) + w_wear*(wear_cost_currency/wear_scale_currency) + w_rqi*(road_penalty_km/road_scale_km)*cargo_sensitivity_multiplier + w_sla*sla_penalty_normalized*urgency_multiplier`. All weights, scales and normalized SLA mapping are [TBD]. Zero-weight terms need no value; missing enabled terms require an explicit fallback or mark the cost unavailable, never silently zero. Do not mix weighted normalized scoring and currency costing without declaring a separate scoring version.
- Emit ranked routes with unit-labelled component values, assumptions, unknown distance, freshness, scoring version and reason. Recompute on relevant evidence/position/job updates and a timer using the scenario clock.
- If all quality evidence is unknown/stale, use fastest available ETA and label quality confidence low/unknown. If no ETA is available, return no recommendation with reasons rather than inventing a baseline.

### 5.5 Use case 2: Road-aware predictive maintenance
 
- Input: health and matched position streams partitioned by `(sim_run_id, asset_id)` before joining. Use `trip_id` and direction from the matched position; health without an explicit trip must resolve to exactly one active trip or remain unmatched.
- Buffer both streams by event time with bounds `join_buffer_s`, `join_buffer_max_events` [TBD], at least covering join tolerance plus allowed lateness. For each health event select the latest valid matched position at or before its event time within `join_tolerance_s` [TBD]; do not select a future position merely because it is closer. Missing/ambiguous positions produce `join_status=unmatched`, never a fabricated segment.
- Finalize when the join watermark passes the health event time, meaning the allowed lateness already subtracted in 6.2 has elapsed for both input streams. Do not subtract/add that allowance a second time. Optional earlier provisional results must reuse a stable `attribution_id` and increment `revision`; consumers upsert/retract rather than double-count. Events beyond lateness are counted and excluded from finalized attribution. Health threshold alerts may still operate without a segment join.
- Compute within-trip deltas in event-time order with positive covered distance. If an interval spans segments, split only when sufficient matched distance evidence exists; otherwise retain an unattributed interval. Re-key finalized attributed records to `segment_id` only after the asset-keyed join. Carry join status, time offset, pass/trip IDs, direction, interval bounds, coverage and source IDs in the output. RQI confirmation consumes independently time-aligned health metrics; it must not wait on an attribution that itself requires the current RQI result.
- Attribute deltas per km: `d(brake_pad_wear_front_pct)/km`, `d(brake_pad_wear_rear_pct)/km`, tyre psi drift (after ambient normalization where `ambient_temp_c` exists), `transmission_temp_c`, mean vibration. Aggregate per segment class (`good`, `degraded`, `poor`) to produce `wear_per_km`. This feeds route cost.
- Alerts (`alert_type=maintenance`): threshold rules on engine, coolant, oil, brake and transmission temperatures and on `diagnostic_trouble_codes` presence. All thresholds `[TBD]`.
- Reference scenario (from the sample `vehicle_health` event): `engine_temp_c` 125, `coolant_temp_c` 115, `brake_temp_front_c` 315.32, DTC `P0217`. Use it as the S4 demo trigger.
- Output topic `health.attributed` (per-segment attributed deltas) and alerts.
- Edge: pad wear is cumulative and monotonic. Treat decreases as a data error (or pad replacement, flag and reset baseline).
### 5.6 Use case 4: Delivery SLA risk
 
- Input: `delivery_job` events plus live position and `rqi`/`route.costs`.
- Fields used: `delivery_window_start`, `delivery_window_end`, `scheduled_delivery_time`, `current_stop_sequence`, `total_stops`, `planned_route_duration_min`, `planned_route_distance_km`, `delivery_priority`.
- `projected_arrival = scenario_now + duration_seconds(remaining_travel_time_s + remaining_dwell_before_target_s)`, using section 5.4 units, current-segment progress and zero/unknown-speed handling. All timestamps are compared on the same scenario clock (6.2); wall-clock `now` is not used during replay/acceleration. If remaining ETA is unavailable, emit unknown SLA status rather than a fabricated arrival.
- Risk levels: `on_track`, `at_risk` (`projected_arrival > window_end - sla_buffer_s` [TBD]), `late` (`projected_arrival > window_end`).
- Output: `alerts` with `alert_type=sla_risk`, with `delay_estimate_s` and a suggestion (switch route using route cost, or reorder stops as a stretch goal).
- Edge: job with window already passed; vehicle off-route; job completed (stop emitting); window crossing midnight.
### 5.7 Use case 12: Idle and fuel waste (build last)
 
- Idle: `speed_kmh == 0 && ignition_on == true` continuously for more than `idle_min_s` [TBD].
- Separate expected idle (at depot or a planned stop within dwell allowance `[TBD]`) from excess idle.
- Fuel waste estimate in litres: `idle_duration_s * idle_fuel_rate_lph / 3600`, using the observed idle-specific rate where available, otherwise flagged `idle_fuel_rate_default` [TBD]. Apply the scenario clock and do not count expected idle as excess waste.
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
| `sim.control` | `sim_run_id` | Simulator clock controller | Scenario clock, backfill completion, pause/end/reset controls |
| `norm.events` | `asset_id` | Condense normalize stage | Unified schema, typed by `event_type` |
| `seg.matched` | `asset_id` | Condense segment-match stage | Position plus `segment_id` |
| `seg.pass_obs` | `segment_id` | Condense pass stage | Per-pass observations (re-keyed) |
| `rqi.segments` | `segment_id` | Condense RQI stage | Segment quality changelog |
| `health.attributed` | `segment_id` | Condense health join | Wear attributed to segment class |
| `route.costs` | `job_id` | Condense route stage | Ranked routes |
| `alerts` | `asset_id` | Condense alert stages | All alert types |
 
Check published topic/partition limits separately from connector count. Topic consolidation is optional, not an automatic fix: define a discriminated envelope, entity key, producer/schema version and consumer filters for every merged stream before changing topology. Do not blindly merge vehicle-keyed positions or health attribution with segment-quality changelogs. Include framework-created state/repartition topics in the topic/ACL budget when applicable.
 
Why re-key: per-vehicle ordering needs `asset_id` keys; per-segment aggregation needs `segment_id` keys, so `seg.pass_obs` is a deliberate re-keyed topic.
 
### 6.2 Processing semantics
 
- At-least-once delivery is assumed. Every processor must be idempotent. Each event carries a deterministic `event_id` (hash of `asset_id`, `timestamp`, `event_type`) for dedupe.
- Event time drives inference, joins, freshness, SLA and simulated idle/dwell intervals. Carry `event_time` (source `timestamp` alias), `ingested_at` and `processed_at` separately; the latter two are real UTC operational times and never substitute for scenario time.
- For each input partition track maximum observed event time. Stage watermark is the minimum of active partition maxima minus `late_tolerance_s` [TBD]; bound reordering buffers and define idle partitions using `partition_idle_timeout_s` [TBD]. Resuming events older than finalized watermark follow the late-event policy. Watermarks never move backwards. Reference tables do not pin event-stream watermarks.
- A clock controller emits monotonic `scenario_now`, mode, run ID and explicit backfill-complete/end-of-run controls on a prefixed control topic. Finalization uses watermarks, not wall-clock sleeps. On verified end-of-run flush, advance finalization to declared run end plus allowed lateness after all input producers have completed. Do not synthesize wall-clock advancement during paused replay.
- Pass silence timeout uses scenario time and stream progress. An idle-partition timeout measured with wall clock only manages operational liveness; it must not manufacture a recovery pass or road-quality change. Stalled/paused runs show a separate operational stale indicator.
- Replay/acceleration applies the same scenario clock to ETA, evidence age, alert expiry and joins. Historical backfill is processed before live-mode watermark advancement; do not interleave old backfill with newer live events and then discard it as late. Finalize/acknowledge backfill completion before switching modes.
- Namespace state by `sim_run_id`; a reset selects a new run namespace and resets downstream/BFF views. Reprocessing the same run follows existing dedupe/upsert semantics; it must not accumulate a second set of passes. Clock control events must be ordered per run and validated against backwards jumps.
- Every stage logs counts: in, out, dropped (with reason). Expose them for the dashboard "pipeline health" view if time allows.
- Kafka clients: retry with exponential backoff, reconnect on broker drop, bounded buffers, graceful shutdown.
### 6.3 Condense deployment and connector budget

- Logical stages are not automatically separate deployed connectors. Condense components independently subscribe/publish to topics; the canvas reflects those links. Verify supported runtime, multi-input/output behaviour and what counts toward the 10-connector workspace limit in the assigned workspace before deploying. Do not assume an orchestration engine or unlimited transforms.
- Proposed physical grouping below is a deployment plan, not verified platform capability. Each grouped processor retains pure logical modules and per-stage metrics. If grouping is unsupported, revise the deployment plan before creating extra connectors; never exceed 10.

| Slot | Proposed deployment | Logical responsibilities | Budget assumption to verify |
|---|---|---|---|
| 1 | Source/ingestion adapter | Four raw feeds, reference and clock/control ingress | One multi-topic ingress; if simulator direct Kafka publishing needs no deployed connector, this slot is unused |
| 2 | Normalize and match | Typed validation, normalization, reference lookup and directed matching | One custom deployment |
| 3 | Journey/pass processor | Vehicle context, baseline snapshots, stop-separated passes, segment-keyed output | One custom deployment |
| 4 | Segment evidence processor | Corroboration, atomic scores, stretch merging, confidence/recovery lifecycle | One custom deployment |
| 5 | Health processor | Asset/time join, attribution and maintenance alerts | One custom deployment |
| 6 | Decision processor | Route cost, target SLA, route-based hazards and optional idle | One deployment with required keyed lookups/repartitioning confirmed |
| 7 | App output adapter | Outputs to BFF/storage | One shared sink; if direct BFF consumption needs none, this slot is unused |
| 8–10 | Reserve | Extra ingress/sink/group split or workspace components already present | Count all existing deployed connectors too |

- Complete `docs/CONNECTOR_BUDGET.md` with actual component names/types, count, input/output topics and verified capabilities; total existing plus new deployments must be <=10. Stop deployment if the verified plan exceeds the limit. Confirm custom transform counting with organizers/workspace documentation; no count is implied merely by the topic list.
- Record the actual mapping in `docs/CONDENSE_MAPPING.md`, including state/key ownership and how cross-key lookups occur. Count raw, reference, clock/control, output, dead-letter and any internal changelog/repartition topics and partitions separately. Ensure framework application/resource names and automatically created topics use the assigned prefix and permitted ACLs; disable unauthorized auto-creation.
- First deployment gate: verify ingress -> actual Condense processing -> output -> app access before widening. Stubs are acceptable for local development only and do not satisfy final acceptance or submission.

---

## 7. Data contracts (PROPOSED, to be reviewed by the team)
 
Conventions: timestamps ISO-8601 UTC with `Z`; speed in km/h; distance in km unless suffixed `_m`; coordinates WGS84 decimal degrees; `schema_version` on every event; all topic payloads JSON.

Examples in 7.1–7.11 are illustrative envelope/payload field views. Section 7.12 defines the required complete wire contracts, including entity-specific envelopes, direction, revisions and freshness; coding agents must combine them rather than emit the partial examples verbatim.
 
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
  "trip_id": "<stable trip/session id for vehicle position/job events>",
  "event_time": "2026-11-28T05:55:14.485Z",
  "producer_id": "<source or processor id>",
  "ingested_at": "<actual UTC receipt time>",
  "processed_at": "<actual UTC processing time>",
  "revision": 1,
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
  "cargo_sensitivity": "<configured sensitivity category, independent of delivery priority>",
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
  "segment_id": "SEG_001", "direction_id": "forward", "road_type": "highway | arterial | city", "length_km": 3.2,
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
  "segment_id": "SEG_001", "direction_id": "forward", "timestamp": "...",
  "rqi": null, "class": "good | degraded | poor | unknown",
  "confidence": null,
  "last_evidence_at": "...", "generated_at": "...", "expires_at": "...",
  "freshness": "unknown | fresh | stale", "last_observed_class": null, "last_observed_rqi": null,
  "evidence": {"n_vehicles": 0, "n_passes": 0, "speed_drop_ratio": null, "baseline_kmh": null, "density": null, "vibration_confirmed": null},
  "state_change": "none | to_poor | to_degraded | to_unknown | cleared",
  "algo_version": "..."
}
```
 
### 7.9 Route cost (`route.costs`, PROPOSED)
 
```json
{
  "job_id": "JOB_9920", "asset_id": "VAN_021", "generated_at": "...",
  "recommended_route_id": "R_B",
  "routes": [{"route_id": "R_A", "total_cost": null, "eta_s": null, "eta_min": null, "fuel_est_l": null, "wear_est": null, "wear_unit": null, "wear_cost_currency": null, "currency_code": null, "road_penalty_km": null, "unknown_distance_km": null, "min_segment_class": "poor", "confidence": null, "normalized_cost_components": {}, "assumptions": [], "last_evidence_at": "...", "expires_at": "...", "freshness": "unknown | fresh | stale"}],
  "scoring_version": "...", "parameter_version": "...",
  "reason_summary": "..."
}
```
 
### 7.10 Alert (`alerts`, PROPOSED)
 
```json
{
  "alert_id": "<uuid>", "alert_type": "hazard_ahead | sla_risk | maintenance | idle",
  "severity": "info | warning | critical", "asset_id": "TRUCK_001", "timestamp": "...",
  "context": {"segment_id": null, "geofence_id": null, "job_id": null, "dtc": null, "delay_estimate_s": null, "metric": null},
  "message": "...", "status": "open | stale | cleared | superseded",
  "trip_id": null, "hazard_episode_id": null, "approach_id": null, "geometry_version": null,
  "direction_id": null, "distance_to_hazard_m": null,
  "last_evidence_at": "...", "generated_at": "...", "expires_at": "...", "freshness": "unknown | fresh | stale"
}
```
 
### 7.11 Ground truth (`sim.ground_truth`, PROPOSED)
 
```json
{"segment_id": "SEG_001", "true_quality": "poor", "scenario_id": "S1", "timestamp": "...", "active": true}
```
 
Used only by the validation harness and the demo's "truth vs detected" view. The pipeline must never read it.

### 7.12 Formal schema and contract requirements (authoritative)

The JSON snippets above illustrate domain fields, not complete wire records. Implement and commit JSON Schema Draft 2020-12 contracts under `schemas/` for each input/output and clock/control event, with discriminated `event_type`, required fields, nullability, finite numeric ranges, enums and explicit units. Validate at ingestion and output. No placeholder ellipses, enum strings joined by `|`, or symbolic coordinates may appear in executable scenario fixtures.

- Common wire envelope: required `schema_version`, `event_id` (existing identity policy in 6.2), `event_type`, `sim_run_id`, `producer_id`, `event_time` (ISO UTC, identical to source `timestamp` when retained), `ingested_at`, `processed_at`, `revision` and `payload`. Simulator-origin events set both operational timestamps at emission; ingress overwrites `ingested_at` with actual receipt time and stamps processing time. Preserve source event time through derived outputs; aggregates use interval end time and publish generation time separately.
- Entity-specific requirements: vehicle events require `asset_id`; segment/reference/traffic events require `segment_id` and `direction_id`, not a fabricated vehicle. Derived events carry source IDs or bounded provenance references and `algo_version`. Key entities and direction must agree with payload. Preserve the legacy payload fields through normalization adapters rather than silently changing their meaning.
- Trips/passes: position and job events carry `trip_id`; matched positions add directed segment and `along_segment_m`. If an input has no trip ID, derive a documented stable trip session, never a new UUID on each message. Pass schema requires `pass_id`, `trip_id`, `asset_id`, `segment_id`, `direction_id`, `revision`, enter/exit times, distance/coverage, moving and elapsed statistics, baseline value/source/time, partial status and quality reasons. Re-entering the same segment creates a new pass; a correction revises the old pass.
- Freshness-bearing output schemas (RQI, hazards, routes, health aggregates) require `last_evidence_at`, `generated_at`, `expires_at` or explicit null with reason, `freshness=unknown|fresh|stale` and `confidence` nullable only with a reason. An emission heartbeat must not overwrite evidence age. Derived freshness cannot be newer than its material inputs.
- RQI requires last-observed class/value, score terms and available weights, support counts, direction and stretch membership/version. Unknown/stale current RQI is null. Hazard schema requires episode/approach IDs, geometry version and lifecycle; stale/superseded is distinct from cleared. Alert schema must support those lifecycle statuses or carry them as an explicit typed lifecycle field.
- Route schema requires `eta_s`, display `eta_min`, `fuel_est_l`, `wear_est` and its unit, `wear_cost_currency` plus currency code when used, `road_penalty_km`, `unknown_distance_km`, per-component normalized costs, parameter/scoring version, assumption/fallback flags and nullable recommendation with reasons. Job schema adds ordered directed segment references, target stop ID, per-stop dwell/completion state and separate `delivery_priority` and `cargo_sensitivity` fields; their mappings remain configurable [TBD].
- Reference geometry declares coordinate order `[latitude, longitude]`, WGS84 degrees, directed endpoints/connectivity, `direction_id`, local tangent derivation and `gradient_pct` in percent. It exposes no ground truth. Use explicit coordinate conversion if a GeoJSON library expects `[longitude, latitude]`.
- Health attribution schema includes `attribution_id`, `revision`, asset/trip/pass and segment/direction, source-health IDs, health/position times, join offset/status, interval/covered distance and metric units. Unmatched records remain asset-keyed diagnostics and cannot enter segment cost aggregates.
- Clock/control schema requires `sim_run_id`, monotonic `scenario_now`, mode (`real_time|accelerated|backfill`), lifecycle (`started|running|backfill_complete|paused|ended|reset`), sequence and declared finalization bounds. Add `<team-prefix>.sim.control` keyed by run to the topic/partition budget; the simulator produces it and affected stages subscribe.
- Unit catalogue: speed km/h; distance `_m`/`_km`; duration `_s`; heading degrees clockwise from north; heading change degrees/s; gradient `_pct` = 100*rise/run; pressure psi; pressure change psi/km; temperature Celsius; vibration m/s² only when supported; fuel rate L/h and amount L; confidence/normalized terms `[0,1]`; RQI `[0,100]`. Never convert car/truck reference ranges as if they were different units.
- Schemas, fixtures, adapters, UI and tests must adopt these fields together. Original snippet names such as `median_speed_kmh`, `fuel_est` and `wear_cost` are deprecated aliases only: explicitly map to the clarified names or reject; do not maintain divergent calculations.

 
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
 
All source timestamps/event times use the simulated clock; operational ingestion/processing times remain real UTC (6.2/7.12). Emit clock/control events and declare scenario time, mode and run ID. Acceleration advances scenario time consistently with vehicle progress, jobs, windows and dwell; it does not change unit conversions. Backfill must complete before newer live watermarks advance; flush/end/reset follows 6.2. Emit rate per vehicle `[TBD]`, with 1 Hz as the working assumption (the samples show about 1 s spacing), subject to platform limits.
 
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
| 8 | Vehicle stopped (signal, depot, delivery) | Duration/tolerance stop detection; retain elapsed and moving statistics, assess supported moving portions separately |
| 9 | Climb or ghat | Reliable gradient in percent and available throttle; missing evidence is unknown |
| 10 | Curves and junctions | Heading change rate filter |
| 11 | Sudden braking for an obstruction | Require a sustained slow stretch, not a spike |
| 12 | Heavy vs light vehicle speed difference | Baseline per `asset_class` |
| 13 | Single vehicle only | Require `n_min_vehicles`; otherwise confidence stays low |
| 14 | Low fleet density (few simulated vehicles) | Use the `segment_traffic` feed or document the limitation |
| 15 | Cold start, no baseline | `class=unknown`, no alarms |
| 16 | Persistent bad road from first observation | Candidate-excluding comparable journey baseline, frozen on entry; never self-normalize using the candidate's own slow history |
| 17 | Recovery or evidence expiry | Independent eligible recovery passes can clear; confidence ageing yields stale/unknown, never good by silence |
| 18 | Alert flapping | Hysteresis, cooldown, dedupe per `(asset_id, geofence_id)` |
| 19 | Off-route vehicle | Detect via match failure; SLA and route stages fall back to nearest route or flag |
| 20 | U-turn or reverse | Match an eligible connected reverse direction using wrapped angle differences and a new traversal; reject impossible transitions |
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
| 32 | Partial passes (vehicle leaves mid-segment, signal lost) | Emit `partial=true` with coverage and pass ID; later revisions upsert, insufficient moving support remains unknown |
 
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
| Pass | `pass_timeout_s`, `stop_speed_max_kmh`, `stop_min_s`, `late_tolerance_s`, partial/revision handling |
| Baseline | `baseline_percentile` (robust journey statistic choice), `baseline_lookback_m`, `baseline_lookback_s`, `baseline_min_samples`, `baseline_min_distance_m`, road-class/speed-limit comparability; separate traffic `hour_bucket`; off-peak windows as in 5.1 |
| Detection | `ratio_poor`, `ratio_good`, `analysis_segment_target_m`, `min_observed_distance_m`, `min_moving_samples`, `merge_gap_max_m`, `merge_gap_max_s`, minimum supported duration [TBD], `density_low_max`, `density_window_s`, `n_min_vehicles`, `window_s`; stretch lengths in 5.1 are examples, not hard gates |
| Confounders | `hcr_max` (degrees/s), `grade_max_pct`, `throttle_high` |
| Scoring | `w_speed`, `w_vib`, `w_tyre`, `rqi_good_min`, `rqi_poor_max`, confidence formula, `rqi_half_life_s` (confidence only), `evidence_max_age_s`, `evidence_conf_min`, `k_recover`, `rqi_heartbeat_s`; vibration references/speed bands and coverage; tyre reference/poor psi-per-km, pressure normalization and minimum interval/distance |
| Geofence | `conf_min`, `geofence_buffer_m`, `lookahead_m` or `lookahead_s`, `alert_cooldown_s` |
| Route | `w_eta`, `w_fuel`, `w_wear`, `w_rqi`, `w_sla`, positive `eta_scale_s`, `fuel_scale_l`, `wear_scale_currency`, `road_scale_km`; `quality_factor` only for unadjusted priors, `urgency_multiplier`, `cargo_sensitivity_multiplier`, wear units/conversion/currency, `wear_per_km_default`, `fresh_s`, per-stop `dwell_s`, unknown-road policy and explicit speed/rate fallbacks |
| SLA | `sla_buffer_s` |
| Maintenance | Thresholds for engine, coolant, oil, brake, transmission temperatures; DTC handling |
| Idle | `idle_min_s`, dwell allowance, `idle_fuel_rate_default` |
| Simulator | Fleet size, emit rate, noise sigmas, traffic profiles, degraded `quality_factor`, bad-fix rate, vibration `k`, wear multipliers, speed-up factor |
| Platform | Topic, partition, message-size, retention and throughput limits (from organizers); verified connector mapping/count, `partition_idle_timeout_s`, bounded reordering buffers, `join_tolerance_s`, `join_buffer_s`, `join_buffer_max_events`, reference/clock-control bootstrap |
 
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
/schemas/                   formal versioned JSON Schemas and complete valid/invalid fixtures
/tests/                     unit, scenario and end-to-end validation
/docs/                      ARCHITECTURE.md, AI_USAGE.md, OPEN_ITEMS.md, PLATFORM_LIMITS.md, CONNECTOR_BUDGET.md, CONDENSE_MAPPING.md, DECLARATIONS.md
/.env.example               variable names only
```
 
Technology: not fixed. The team has skills in Java, data analytics, frontend, mobile and DevOps. Pick the language for `core/` and the simulator based on what Condense stages can run (open item). Keep `core/` portable. State the chosen stack and reasons in `docs/ARCHITECTURE.md`.
 
Declarations file (`docs/DECLARATIONS.md`) must list: reused frontend code, third-party libraries and licenses, datasets and media, AI tools used and outputs, outside help received, which parts are simulated.
 
---
 
## 13. Testing and acceptance
 
### 13.1 Unit tests (in `core/`)
 
Segment matching (359/1 wraparound, local tangents, missing GPS fields, boundaries, short skipped segments, wrong direction and parallel roads); stop-separated moving/elapsed statistics and partial-pass revisions; candidate-excluding journey baselines and always-poor-from-start cases; adjacency merging; each normalized score term, invalid ranges and zero available weight; confidence-only ageing, stale/unknown and supported recovery; directed-route hazard approach/dedupe; route/fuel units, partial current segments, zero/missing speed, cost scaling and urgency versus fragility; buffered asset/time health joins, unmatched and late revisions; schemas and freshness; accelerated/backfill clocks, watermark finalization and run reset; target-specific SLA and idle conversions.
 
### 13.2 Scenario tests
 
| Scenario | Expected result (numeric tolerances `[TBD]`) |
|---|---|
| S1 | Poor segment detected using comparable journey context, including when poor from first observation; hazard issued; silence makes it stale/unknown, independent eligible recovery clears it |
| S2 | Off-peak journey evidence persists with explicit freshness into daytime comparison; a new hour bucket or daytime congestion does not erase or independently clear the road assessment |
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
 
1. Verify the physical connector plan/count and a deployed Condense input -> transform -> output slice (6.3); then world config, formal schemas and the segment-based speed model for S1.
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
| 1 | Final thresholds, normalization references and weights (section 11) | Before RQI and route cost can be validated | Team to provide; candidate-excluding journey baseline and confidence-only ageing follow revised 5.2 |
| 2 | How Condense stages, connectors and transforms are authored; supported languages | Before writing `adapters/condense/` | Ask in `#condense-help` or check `#hackathon-resources` |
| 3 | Platform limits and verified physical connector budget | Before deployment/fleet sizing | Complete 6.3 mapping; count existing connectors plus new, reserve <=10, include control/internal topics and ACLs |
| 4 | How the dashboard receives data from Condense (HTTP sink, WebSocket, Kafka consumer in a BFF) | Before building `api/` | Never expose Kafka credentials to the browser |
| 5 | Whether the simulator counts as "backend" under the build-window rule | Immediately | Ask organizers in `#general-queries` |
| 6 | Traffic density source: add `segment_traffic` feed or derive from fleet counts | Before RQI | Recommended: add the feed (low fleet density is otherwise thin); declare it as simulated |
| 7 | Vibration in position events vs only in health events | Before simulator schema freeze | Recommended: in position events too (simpler); keeps health join for wear |
| 8 | Route-based hazard projection when no active route exists | Before geofence stage | Default: remaining directed active route; unique topology-constrained fallback only with uncertainty; no radius-only alert |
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
 
