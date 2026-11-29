# Route cost and delivery SLA stage (Phase 2, role `decide`)

Added 29 November 2026 (IST). Status: implemented and tested offline with broker doubles and a full synthetic run; **not yet deployed**. The live proof needs the two topics and the Transform below, which only the workspace owner can create. Nothing here moves processing out of Condense: the stage is a Condense worker like the others.

## What it does

`road-qi-decisions` (`ROAD_QI_STAGE=decide`) reads three topics and writes one:

| Direction | Topic (suggested name) | Event type / key | Writer |
| --- | --- | --- | --- |
| In | `batch-ao_-positions-matched-scoring` | `matched_position` / asset_id | matcher (exists) |
| In | `batch-ao_-rqi-segments` | `rqi_segment` / segment_id | scorer (exists) |
| In | `batch-ao_-delivery-jobs` (new) | `delivery_job` / asset_id | simulator (`KAFKA_JOBS_TOPIC`) |
| Out | `batch-ao_-job-decisions` (new) | `route_costs` and `alert` / job_id | this stage |

Per job it ranks the candidate routes (spec 5.4) and judges the delivery window (spec 5.6):

- **Where the vehicle is:** only the rest of the current segment and downstream segments count. A route that no longer contains the vehicle's segment is dropped; no route at all means "off route", not a made-up answer.
- **Speed used per leg:** the vehicle's live speed for its current segment, else fresh observed moving speed from RQI (`baseline * speed_drop_ratio`), else a positive free-flow prior that is flagged as an assumption. A stopped vehicle never divides by zero; a flagged fallback is used.
- **Road quality:** fresh RQI class only. Unknown or expired evidence adds unknown distance and no wear or road penalty; it is never scored as good.
- **Cost:** ETA, fuel, wear (unit labelled, never currency), road penalty, SLA term; each divided by a fixed scale, weighted, urgency and cargo multipliers applied. Every number carries its unit and the assumptions behind it.
- **SLA:** projected arrival against the window end on the scenario clock: `on_track`, `at_risk` (within `sla_buffer_s`), `late`. Alerts are published on status changes only (open, then cleared when back on track or when the job arrives or completes). Arrival ends the job and publishes its outcome.

All parameters are in `config/routing.dev.json` and are **PROPOSED, not validated** (`config/routing.json` is the all-null production profile and the stage refuses to start with it). Candidate routes come from the job event. `config/route-network.dev.json` adds three route-only detour roads (DETOUR_1 to DETOUR_3) that no simulated vehicle drives: they have no road-quality evidence, so a route over them is costed with the flagged prior and the reason text says "low confidence". The matcher and its reference bundle are unchanged.

## Behaviour you should expect (honest limits)

- The synthetic scenario has three trucks and a run only gets RQI after three independent passes, so inside one run the observed-speed path appears late. Most early estimates use the vehicle's live speed plus the prior. The slow stretch still makes the first truck late as soon as it enters it (live speed about 25 km/h).
- Offline result of the whole chain (1,108 positions, three jobs): JOB_9921 raises a critical alert when its truck enters HW_SLOW, then clears on arrival with outcome "late"; JOB_9922 stays on track; JOB_9923 raises a warning. Statuses depend on the fixture windows in `sim/scenarios/jobs.json` and are not customer data.
- State is rebuilt on every start from the retained input topics; history before the start offsets publishes nothing, so a restart does not re-flood. Input needs to stay inside topic retention (the default of 30 minutes is enough for one run); the simulator re-publishes job state every 60 scenario seconds so jobs survive a rebuild.
- At least once, no offset commits, one replica. Outputs are upserted downstream by (run, job) with the greatest revision; revisions come from the scenario clock so replays reproduce them.
- Not built: hazard stage, stop reordering, wear and fuel from real health or observed rates (flagged defaults are used), per-stop dwell beyond the job's value, multiple replicas.

## Topic budget

The workspace has eight topics today (the six active ones plus the unused `positions-matched-v2` and `road-evidence`). Two new topics make ten, the user-reported ceiling that organizers have not confirmed. If the ceiling is real, free two first: `positions-matched-v2` and `road-evidence` are not used by any current binding ([TOPICS_AND_FRONTEND.md](TOPICS_AND_FRONTEND.md)). Deleting them is the owner's decision; this repository never deletes topics. Components: this adds a fifth processing deployment next to normalizer, matcher, passes and scorer, within the ten-connector rule if the rest of the workspace allows it ([CONNECTOR_BUDGET.md](CONNECTOR_BUDGET.md)).

## Deploy (owner steps, one at a time)

1. **Topics.** Create `batch-ao_-delivery-jobs` and `batch-ao_-job-decisions` (partition count is free; 1 or 2 both work; request 24 hours retention if the organizers allow). Name them with the assigned prefix exactly.
2. **Publish the image.** Build and publish the repository image as the next unused version (new files: `adapters/condense/decision_worker.py`, `core/routing.py`, three schemas, `config/routing*.json`, `config/route-network.dev.json`). Existing workers do not need redeploying.
3. **Declare variables.** In a new application draft import [../deploy/condense/road-qi-decisions-variables.json](../deploy/condense/road-qi-decisions-variables.json), save, publish, then deploy one replica named `road-qi-decisions` with:

| Variable | Value |
| --- | --- |
| `ROAD_QI_STAGE` | `decide` |
| `ROAD_QI_ROUTING_PROFILE` | `proposed-dev` |
| `KAFKA_INPUT_TOPIC` | `batch-ao_-positions-matched-scoring` |
| `KAFKA_RQI_TOPIC` | `batch-ao_-rqi-segments` |
| `KAFKA_JOBS_TOPIC` | `batch-ao_-delivery-jobs` |
| `KAFKA_OUTPUT_TOPIC` | `batch-ao_-job-decisions` |
| `KAFKA_CONSUMER_GROUP` | `batch-ao_-decisions-v1` (only a client label: no offsets are committed) |
| connection and SASL values | the same private values as the other workers |

   Watch the logs for `decision_started` and later `decision_output_confirmed type=route_costs`. `decision_partial_history` means some input already expired; publish a fresh run.
4. **Publish a run with jobs.** In the publisher terminal add `export KAFKA_JOBS_TOPIC='batch-ao_-delivery-jobs'` next to the existing exports from [SCORING_RUNBOOK.md](SCORING_RUNBOOK.md), then run the publisher as before. It now also emits job events (start, 60-second heartbeats, one completion per truck).
5. **Point the BFF at the decisions.** Set `KAFKA_DECISIONS_TOPIC=batch-ao_-job-decisions` in the BFF's environment and restart it. `/api/jobs` then returns real jobs and `meta.capabilities` shows `routes`, `jobs` and `alerts` true; hazards, health and idle stay "not deployed".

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
- Nothing is published: check that the publisher exports `KAFKA_JOBS_TOPIC`; without job events there is nothing to decide. Also check the RQI and matched topics have records for the same run.
- `decision_output_unconfirmed`: the output topic rejected the write (permissions or limits); the process stops by design and should be restarted after fixing it.
