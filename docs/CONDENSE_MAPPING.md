# Condense pipeline mapping

Updated 29 November 2026 (IST). Topic prefix is `batch-ao_-`. Current baseline `afd69ae`; the live rerouting upgrade is pending verification.

| Role / deployment | Reads | Writes | Behavior |
| --- | --- | --- | --- |
| simulate / road-qi-simulator | Synthetic scenario; job-decisions | positions, sim-control, road-evidence-v2 | Three probes then fourth-truck decision feedback; one independent source |
| normalize / road-qi | positions | positions-normalized | Validates position and units/provenance |
| match / road-qi-matcher | positions-normalized | positions-matched-scoring | Directed match and explicit unmatched diagnostics |
| passes / road-qi-passes | positions-matched-scoring | road-evidence-v2 | Per-vehicle pass and prior-journey statistics |
| rqi / road-qi-scorer | road-evidence-v2 | rqi-segments | Independent-vehicle speed evidence, traffic context and freshness |
| decide / road-qi-decisions | positions-matched-scoring, rqi-segments; bundled jobs | job-decisions | Route costs, SLA status, alerts and route adoption from movement |
| FastAPI on Render | rqi-segments, positions-matched-scoring, job-decisions | REST/SSE | Read-side in-memory projection for Vercel apps |

Positions and matched events use asset keys, scores and passes use segment keys, controls use run keys, and delivery outputs use job keys. Evidence combines pass_observation, segment_traffic and sim_control; all evidence writers use partition 0. Inspect event_type before decoding.

## Geometry and jobs

- Matcher and scoring workers load `config/reference-segments.rerouting.dev.json`, containing the original roads plus connected DETOUR_1/2/3.
- The frontend/BFF geometry uses `config/reference-segments.dev.json` plus `config/route-network.dev.json`. Coordinates use latitude/longitude; GeoJSON reverses that order.
- Decisions load `config/jobs.four-trucks.dev.json`; JOB_9924 belongs to TRUCK_004. Route R_A is the main corridor and R_B includes the detour. Original three-truck files remain available for offline regression.
- The simulator consumes same-run JOB_9924 recommendations, then publishes detour GPS. Decisions change the job's planned route only after matched movement confirms the alternative.

## Profiles, deployment and recovery

Scoring uses `ROAD_QI_SCORING_PROFILE=proposed-dev`; decisions use `ROAD_QI_ROUTING_PROFILE=proposed-dev`. The source uses `ROAD_QI_STAGE=simulate`, its own `KAFKA_CONSUMER_GROUP`, `KAFKA_DECISIONS_TOPIC` and optional `ROAD_QI_SIM_SPEEDUP`. Full declarations and rollout order are in [SIMULATOR_RUNBOOK.md](SIMULATOR_RUNBOOK.md).

One replica per role. Seven active topics include job-decisions. No new topic is needed for rerouting. Match/pass/score reconstruction requires complete retained history and fixed layouts. Historical normalized-v2/matched-v2/road-evidence examples do not select the current bindings. See [TOPICS_AND_FRONTEND.md](TOPICS_AND_FRONTEND.md) for exact names and fields.
