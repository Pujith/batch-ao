# Route cost and delivery SLA stage (Phase 2, role `decide`)

Added 29 November 2026 (IST), jobs hardcoded the same day. Status: original route/SLA outputs are live and observed through user records and Render ingestion. The latest movement-confirmed fourth-truck upgrade passed offline tests and awaits live rollout. The output topic `batch-ao_-job-decisions` carries live route snapshots and alerts; the deployment steps below also apply when updating its image. Nothing here moves processing out of Condense: the stage is a Condense worker like the others.

## Route acceptance from movement

In the hosted rerouting demo, the source reads a same-run R_B recommendation before driving TRUCK_004 along the detour. When the decision worker receives a matched observation on a segment that belongs uniquely to the alternative route, it updates the job's planned route. Subsequent route snapshots, deadline assessments and arrival detection use that route; `reason_summary` records the change from R_A to R_B. Route recommendations alone do not update the plan. See [SIMULATOR_RUNBOOK.md](SIMULATOR_RUNBOOK.md#fourth-truck-follows-the-recommendation).

## Hosted four-truck source

The latest decision worker loads `config/jobs.four-trucks.dev.json`, extending the three original jobs with JOB_9924 for TRUCK_004 (driver DRV_504, deadline 500 seconds after departure). The original three-job configuration remains an offline test fixture. The hosted simulator defaults to three probe trucks departing 60 seconds apart, followed by the fourth truck after the probes finish. Deploy both updated images to show four vehicles with delivery cards; see [SIMULATOR_RUNBOOK.md](SIMULATOR_RUNBOOK.md#four-truck-feed).

## Clock correction after the first live delivery run

The first live run `delivery-demo-b560e2d606f7-000001` confirmed nine route snapshots and three alert events. Its JOB_9921 completed payload used 15:56:34.638Z against a 15:49:55.105Z deadline and reported a 400-second delay. Review found that the worker used the latest timestamp across its two topics for arrival, so an ahead-of-position RQI event could inflate the delay and suppress intermediate evaluations (`no_current_position`). Treat that run's timing as unverified.

The corrected worker evaluates a position update at that vehicle observation's event time and completes arrival at the arrival position's event time. Road scores cannot advance the vehicle decision clock, and scores dated after an evaluation are excluded from it. Another vehicle arriving ahead on a different partition cannot stamp this vehicle's arrival. Evaluation still uses the latest stored road score rather than a full historical road-score lookup; unavailable evidence falls back to the labelled prior.

Deploy a newly built image containing this correction for `road-qi-decisions`, preserving its existing environment values and one replica. Start a fresh run with a new run label after startup. Fetch that run's completed job snapshots and check arrival timestamps against matched positions. Earlier output records remain historical evidence of the previous implementation.

## Delivery time-window pipeline

Phase 2 has live route/SLA evidence. Phase 3 UI views are available with fixtures; health and idle inference remain unavailable in the current Kafka backend. This walkthrough uses the live delivery pipeline.

Delivery decisions run in the existing `road-qi-decisions` Transform with `ROAD_QI_STAGE=decide`. Route ranking and delivery-window evaluation share that worker and its output topic. Phase 3 vehicle health, maintenance and idle views can operate alongside it; the current decision worker has inputs for matched positions and RQI only. Integrating Phase 3 telemetry into ETA or maintenance-based route eligibility requires an additional input contract and implementation.

```mermaid
flowchart TD
    P[Matched vehicle positions] --> D[Delivery decision worker]
    R[Road scores and observed speeds] --> D
    J[Delivery jobs and candidate routes] --> D
    D --> T[Job decisions topic]
    T --> B[Backend projection]
    B --> F[Fleet deliveries and routes]
    B --> M[Driver delivery and delay cards]
```

### Processing sequence

1. The simulator writes raw GPS positions to `batch-ao_-positions`. Normalization, matching and scoring provide the existing matched-position and RQI streams.
2. The decision worker reads `batch-ao_-positions-matched-scoring` and `batch-ao_-rqi-segments`. Its job definitions come from `config/jobs.four-trucks.dev.json`. Each truck's first matched position creates its delivery job for that simulation run.
3. The worker calculates travel time for the remaining route and adds the job's remaining dwell time. It uses the scenario clock so accelerated simulation can be compared consistently with the delivery deadline. Position-driven evaluations normally run every `eval_interval_s` (currently 10 scenario seconds); changed job or road evidence can trigger an earlier evaluation. Arrival is checked on each position.
4. It compares projected arrival with the job's deadline and the configured 60-second buffer, ranks the remaining route candidates, and generates a suggestion when another candidate improves SLA status.
5. It writes `route_costs` snapshots and `alert` lifecycle events to `batch-ao_-job-decisions`, keyed by `job_id`. Consumers distinguish these two event types and project their latest revisions within the selected simulation run.
6. The BFF consumes that topic through `KAFKA_DECISIONS_TOPIC`. The manager sees the delivery board, route comparison and delay alerts. The driver sees the assigned job, recommended route, ETA and warning through the driver endpoints.
7. Arrival within 30 metres of the planned route's end completes the job, records the actual delivery outcome, clears any open delay alert and ends route evaluation for that job.

### Window settings and exact decisions

The current fixture windows are relative to each vehicle's first matched position in its run.

| Job | Vehicle | Delivery deadline after departure |
| --- | --- | --- |
| `JOB_9921` | `TRUCK_001` | 330 seconds (5 minutes 30 seconds) |
| `JOB_9922` | `TRUCK_002` | 500 seconds (8 minutes 20 seconds) |
| `JOB_9923` | `TRUCK_003` | 420 seconds (7 minutes) |

| Decision | Current rule |
| --- | --- |
| `on_track` | Projected arrival is at least 60 seconds before the deadline |
| `at_risk` | Projected arrival is later than deadline minus 60 seconds and at or before the deadline |
| `late` | Projected arrival is after the deadline |
| `unknown` | No remaining route can be evaluated |
| Completed delivery | Arrival at or before the deadline is on time; arrival after it is late |

For example, a 10:30 deadline gives `on_track` at 10:29:00, `at_risk` at 10:29:01 through 10:30:00, and `late` after 10:30:00. All example times use the same clock.

The contract carries both `delivery_window_start` and `delivery_window_end`. The implemented SLA decision compares against the end. It does not enforce waiting for an early-arrival opening time. Missing or older-than-60-second vehicle positions suppress a new evaluation; the frontend must retain the timestamp of the last decision and handle its freshness. A route suggestion is advisory. A later matched observation on a segment unique to the alternative confirms adoption and updates the planned route. Stop reordering remains outside this implementation.

### Frontend fields and endpoints

Paths below are relative to the Kafka event. The BFF maps these into the API response types described in [FRONTEND.md](FRONTEND.md).

| Frontend feature | Decision event fields | API |
| --- | --- | --- |
| Manager delivery board | `payload.job`, `payload.sla.status`, `payload.sla.projected_arrival`, `payload.sla.delay_estimate_s` | `/api/jobs`, `/api/jobs/{id}` |
| Route comparison and selection advice | `payload.routes`, `payload.recommended_route_id`, `payload.reason_summary` | `/api/jobs/{id}/routes` |
| Manager delay feed | `alert` events with `payload.alert_type=sla_risk` and `payload.status` open/cleared | `/api/alerts` |
| Driver delivery and recommendation | Assigned vehicle's projected job and routes | `/api/driver/job?vehicle=TRUCK_001` |
| Driver delay warning | Assigned vehicle's projected alerts | `/api/driver/alerts?vehicle=TRUCK_001` |
| At-risk summary | Active job statuses projected by the BFF | `/api/metrics` |

With Phase 2 assumed deployed, verify that the deployed backend has `KAFKA_DECISIONS_TOPIC=batch-ao_-job-decisions`. [FRONTEND_DEPLOYMENT_HANDOFF.md](FRONTEND_DEPLOYMENT_HANDOFF.md) distinguishes the Vercel mock API from a continuously running Kafka reader. The live frontend needs a backend projection fed by that reader. A Vercel mock deployment serves fixture decisions even when the Condense worker is running.

### Demonstrate the delivery decision

1. Keep the decisions worker running, then start a fresh evidence-enabled simulator run using [SCORING_RUNBOOK.md](SCORING_RUNBOOK.md). Startup replay rebuilds state silently; fresh inputs trigger published decisions.
2. Select that exact run in the manager dashboard. Open `JOB_9921`, show its delivery deadline and projected arrival, then follow its truck into `HW_SLOW`.
3. Show its SLA change and delay alert. Open the route comparison to explain the recommendation and assumptions about detour roads.
4. Open the driver page for `TRUCK_001` and show the same job and delay warning. Phase 3 vehicle information remains available in its own views under the deployment assumption above.
5. At arrival, show the completed job and delivery outcome. Compare `JOB_9922`, whose wider fixture deadline should keep it on track, with the tighter windows. The existing offline fixture verification records a late outcome for `JOB_9921` and a warning for `JOB_9923`.

## What it does

`road-qi-decisions` (`ROAD_QI_STAGE=decide`) reads two existing topics and writes one new topic:

| Direction | Topic | Event type / key | Writer |
| --- | --- | --- | --- |
| In | `batch-ao_-positions-matched-scoring` | `matched_position` / asset_id | matcher (exists) |
| In | `batch-ao_-rqi-segments` | `rqi_segment` / segment_id | scorer (exists) |
| Out | `batch-ao_-job-decisions` | `route_costs` and `alert` / job_id | this stage (topic exists) |

**Jobs are hardcoded, not a topic.** `config/jobs.four-trucks.dev.json` holds four synthetic delivery jobs (JOB_9921 to JOB_9924 for TRUCK_001 to TRUCK_004) and the candidate routes. A job starts when its vehicle's **first matched position of a run** arrives, and its window end is that moment plus `window_end_offset_s` (330, 500 and 420 seconds). The same inputs always give the same job, so a replay reproduces everything. The planner still accepts `delivery_job` events (the contract and tests use them), but no producer or topic exists for them now. If jobs should come from a real dispatcher later, add a topic then.

Per job it ranks the candidate routes (spec 5.4) and judges the delivery window (spec 5.6):

- **Where the vehicle is:** only the rest of the current segment and downstream segments count. A route that no longer contains the vehicle's segment is dropped; no route at all means "off route", not a made-up answer.
- **Speed used per leg:** the vehicle's live speed for its current segment, else fresh observed moving speed from RQI (`baseline * speed_drop_ratio`), else a positive free-flow prior that is flagged as an assumption. A stopped vehicle never divides by zero; a flagged fallback is used.
- **Road quality:** fresh RQI class only. Unknown or expired evidence adds unknown distance and no wear or road penalty; it is never scored as good.
- **Cost:** ETA, fuel, wear (unit labelled, never currency), road penalty, SLA term; each divided by a fixed scale, weighted, urgency and cargo multipliers applied. Every number carries its unit and the assumptions behind it.
- **SLA:** projected arrival against the window end on the scenario clock: `on_track`, `at_risk` (within `sla_buffer_s`), `late`. Alerts are published on status changes only (open, then cleared when back on track or when the job arrives). Arrival ends the job and publishes its outcome.

All parameters are in `config/routing.dev.json` and are **PROPOSED, not validated** (`config/routing.json` is the all-null production profile and the stage refuses to start with it). `config/route-network.dev.json` defines DETOUR_1 to DETOUR_3. The hosted fourth truck can follow them after recommendation feedback; the matcher loads their connected geometry from `config/reference-segments.rerouting.dev.json`. With fewer than three independent supporting vehicles on the detour, its quality remains unknown and the flagged prior is used.

## Behaviour you should expect (honest limits)

- The original offline scenario has three trucks and a run only gets RQI after three independent passes, so inside that fixture the observed-speed path appears late. The hosted scenario delays a fourth truck to let it use this evidence. Most early estimates use the vehicle's live speed plus the prior. The slow stretch still makes the first truck late as soon as it enters it (live speed about 25 km/h).
- Offline result of the whole chain (1,108 positions, three jobs): JOB_9921 raises a critical alert when its truck enters HW_SLOW, then clears on arrival with outcome "late"; JOB_9922 stays on track; JOB_9923 raises a warning. Statuses depend on the fixture windows and are not customer data.
- State is rebuilt on every start from the retained input topics; history before the start offsets publishes nothing, so a restart does not re-flood. A job's window counts from its vehicle's first matched position, so a rebuild that no longer has that position would shift the window; restart correctness therefore depends on retaining the full job-start and evidence history.
- At least once, no offset commits, one replica. Outputs are upserted downstream by (run, job) with the greatest revision; revisions come from the scenario clock so replays reproduce them.
- Not built: hazard stage, stop reordering, wear and fuel from real health or observed rates (flagged defaults are used), per-stop dwell beyond the job's value, multiple replicas, real dispatcher input.

## Retention

A 30-minute topic can support a short rehearsal while its required inputs remain retained. It does not guarantee recovery for a long-running source or finished runs. The decision stage logs `decision_partial_history` and continues when history is missing, which can shift a reconstructed job's departure and deadline. The matcher, passes and scorer have stronger history guards and fail when required prefixes have expired.

Verify every effective topic setting and prefer the requested one-day demo retention where the organizers permit it. Existing records cannot be restored by changing offsets or increasing retention later. The BFF's current process holds projections in memory; a restart can rebuild only records still retained on Kafka. Retention alone does not immediately erase an already running in-memory view.

## Topic budget

The intended flow uses seven topic names including job-decisions. With the two previously seen unused names, the earlier physical inventory would total nine; the current broker list needs owner verification. No further topic is needed. `positions-matched-v2` and `road-evidence` are not used by any current binding ([TOPICS_AND_FRONTEND.md](TOPICS_AND_FRONTEND.md)); deleting them is the owner's decision and this repository never deletes topics. Components: this adds a fifth processing deployment next to normalizer, matcher, passes and scorer, within the ten-connector rule if the rest of the workspace allows it ([CONNECTOR_BUDGET.md](CONNECTOR_BUDGET.md)).

## Original decision-stage addition and latest upgrade

| Part | Change |
| --- | --- |
| Original decision-stage addition | Adds the decide worker; the newest rerouting release also updates matching/scoring references as described in SIMULATOR_RUNBOOK |
| Topics | None to create (`job-decisions` exists). The two inputs are existing topics |
| Transform `road-qi-decisions` | Update the existing deployment from the newly published image with the bindings below |
| Hosted simulator | Updated source reads job-decisions; import its feedback variables before publication |
| BFF (outside Condense) | Add `KAFKA_DECISIONS_TOPIC` |

## Deploy (owner steps, one at a time)

1. **Publish the image.** Build and publish the repository image as the next unused version (new files: `adapters/condense/decision_worker.py`, `core/routing.py`, three schemas, `config/routing*.json`, `config/jobs.four-trucks.dev.json`, `config/route-network.dev.json`). For the full rerouting upgrade, follow the simulator guide and update matcher, passes, scorer and decisions before the source.
2. **Declare variables.** In a new application draft import [../deploy/condense/road-qi-decisions-variables.json](../deploy/condense/road-qi-decisions-variables.json), save, publish, then deploy one replica named `road-qi-decisions` with:

| Variable | Value |
| --- | --- |
| `ROAD_QI_STAGE` | `decide` |
| `ROAD_QI_ROUTING_PROFILE` | `proposed-dev` |
| `KAFKA_INPUT_TOPIC` | `batch-ao_-positions-matched-scoring` |
| `KAFKA_RQI_TOPIC` | `batch-ao_-rqi-segments` |
| `KAFKA_OUTPUT_TOPIC` | `batch-ao_-job-decisions` |
| `KAFKA_CONSUMER_GROUP` | `batch-ao_-decisions-v1` (only a client label: no offsets are committed) |
| connection and SASL values | the same private values as the other workers |

   Watch the logs for `decision_started` and, once a run produces matched positions, `decision_output_confirmed type=route_costs`. `decision_partial_history` means some input already expired; publish a fresh run.
3. **Publish a run.** Run the publisher as in [SCORING_RUNBOOK.md](SCORING_RUNBOOK.md); no job variable is needed. Jobs start with each truck's first matched position.
4. **Point the BFF at the decisions.** Set `KAFKA_DECISIONS_TOPIC=batch-ao_-job-decisions` in the BFF's environment and restart it. `/api/jobs` then returns real jobs and `meta.capabilities` shows `routes`, `jobs` and `alerts` true; hazards, health and idle stay "not deployed".

## Verify

```sh
curl -s localhost:8000/api/jobs | python3 -m json.tool | head -40      # real jobs, SLA status, ranked routes
curl -s localhost:8000/api/alerts | python3 -m json.tool | head -30   # open delivery alerts
curl -s localhost:8000/api/metrics                                    # deliveries_at_risk from real decisions
```

In the dashboard, the Routes and Deliveries tabs and the alert feed show the decisions (the source chip stays "Synthetic scenario via Kafka"); the driver app shows the delivery card, the recommended route and the delay warning. Offline checks that need no broker: `python -m unittest tests.test_routing tests.test_decision_worker` and, with FastAPI installed, `tests.test_bff_kafka tests.test_bff_api tests.test_bff_mock_api`.

## Troubleshooting

- `decision_required_topic_unavailable`: a topic name is wrong or not created, or the user lacks permission on it.
- `routing_parameters_not_ratified`: `ROAD_QI_ROUTING_PROFILE` is missing or not `proposed-dev`.
- Nothing is published: check that the RQI and matched topics have records for the same run, and that the matched positions are `matched` (unmatched ones never start a job). Bundled jobs cover TRUCK_001 through TRUCK_004.
- `decision_output_unconfirmed`: the output topic rejected the write (permissions or limits); the process stops by design and should be restarted after fixing it.
