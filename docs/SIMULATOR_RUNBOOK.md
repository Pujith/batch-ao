# Continuous simulator deployment

Updated 29 November 2026. The source can run as its own Condense deployment, independent of the IDE. Deployment name `road-qi-simulator`, role `ROAD_QI_STAGE=simulate`, one replica. The existing publisher runs continuously (`cycles=0`) at normal speed (`speedup=1`) using the four-truck highway scenario and default run label `road-demo`. Each cycle has a fresh run ID; a process restart also generates a new run ID.

## Publish and deploy

1. Pull main in the Condense application IDE, using `/home/condense/workspace/batch-ao` as repository root.
2. Import [road-qi-simulator-variables.json](../deploy/condense/road-qi-simulator-variables.json) in the draft environment editor. It contains the last assigned connection values and the three existing output topics. Enter the password privately and save the declarations before publishing.
3. Publish the next unused image version. The root Dockerfile now includes the `sim` package and bundled scenario, and the role dispatcher accepts `simulate`.
4. Deploy an Input Connector named `road-qi-simulator` from that version, with exactly one replica. Start with the same resource settings used for the small existing workers. Check logs and resource usage after deployment.
5. Stop any IDE publisher still running to keep one intended source. Keep normalize, match, passes, rqi and decide workers running.
6. Check `sim_cycle_started`, `sim_first_position_confirmed`, `sim_progress` and `sim_cycle_confirmed`. After confirmation the next cycle begins automatically. Normal speed means a cycle takes several minutes.
7. Inspect Render `/healthz` and `/api/meta` for connectivity and increasing applied counts. Select the new run in the dashboard. Repeat cycles are separate runs, so earlier run results do not accumulate into the selected run.

## Deployment environment

| Variable | Value |
| --- | --- |
| `ROAD_QI_STAGE` | `simulate` |
| `KAFKA_BOOTSTRAP_SERVERS` | `20.219.168.118:9093` |
| `KAFKA_SECURITY_PROTOCOL` | `SASL_PLAINTEXT` |
| `KAFKA_TOPIC_PREFIX` | `batch-ao_` |
| `KAFKA_INPUT_TOPIC` | `batch-ao_-positions` |
| `KAFKA_CONTROL_TOPIC` | `batch-ao_-sim-control` |
| `KAFKA_EVIDENCE_TOPIC` | `batch-ao_-road-evidence-v2` |
| `KAFKA_SASL_MECHANISM` | `SCRAM-SHA-512` |
| `KAFKA_SASL_USERNAME` | `batch-ao` |
| `KAFKA_SASL_PASSWORD` | Enter privately |
| `KAFKA_SSL_CA_LOCATION` | Empty |

Condense's built-in title should be `road-qi-simulator`. In this publisher `KAFKA_INPUT_TOPIC` names the raw-position destination. The source reads recommendations using its own consumer label. Traffic and copied control events go to evidence partition 0. All three topics must already exist. A missing password in a deployed process reports a configuration error rather than waiting for a terminal prompt.

## Lifecycle and scope

This adds one source deployment alongside five processing workers, with no additional topic. Check the actual workspace connector total against the organizer limit before deployment. Stop the source deployment when the demo is over. Continuous publishing stays subject to topic quotas, retention and the existing workers' replay limits; monitor resource use and errors for longer runs.

The deployed container receives SIGTERM/SIGINT through the normal publisher shutdown path. Successful shutdown marks the active run paused; abrupt termination can leave it without a final control event. Bounded publish failures exit the source; check the Condense deployment status and restart policy if it stops. The IDE lifecycle no longer owns the source process. This deployment is prepared in source and covered by local tests; the image build and live rollout remain to be verified in Condense.

## Four-truck feed

The hosted `simulate` role defaults to `sim/scenarios/highway.four-trucks.json`. It generates TRUCK_001 through TRUCK_004 with 60-second gaps for the first three probe trucks. The fourth departs 15 scenario seconds after the probe stream finishes, so the scorer can establish evidence before it reaches the junction. Jobs JOB_9921 through JOB_9924 are supplied by the decision worker's `config/jobs.four-trucks.dev.json`. Republish and deploy the updated source and decision-worker images for the fourth vehicle to receive delivery decisions. The three source output topics stay the same; the additional feedback settings are listed below.

Each position supplies run/trip/event IDs, heavy-vehicle class, device ID, UTC observation time, latitude, longitude, speed, heading, ignition and simulated odometer. Trucks cruise around 90 km/h, slow to around 25 km/h on the synthetic slow segment and recover afterward. The publisher also supplies lifecycle clock events and explicitly synthetic traffic density. Normalization, matching, passes, scores and route/SLA decisions are produced downstream. Fuel consumption, vibration, tyre pressure and measured driver health are not source telemetry in this scenario.

The CLI without the simulate role keeps the original three-truck fixture. An explicit `--scenario sim/scenarios/highway.four-trucks.json` selects four trucks from the terminal too. New hosted cycles have four vehicles; the selected run controls which vehicles the frontend shows. Trucks appear as they depart. The fourth starts after the first three have supplied evidence; four simultaneous moving markers are not the goal of this scenario.

## Fourth truck follows the recommendation

The hosted four-truck scenario enables `reroute_fourth`. The first three trucks take the main road and establish independent slowdown evidence. The fourth starts afterward on HW_APPROACH. Before entering the slow segment, the source reads the decisions topic and requires a fresh, active JOB_9924 recommendation for R_B in the same simulation run. It drains queued updates and uses the highest applicable revision. Foreign-run, future, stale and superseded recommendations cannot trigger the turn.

After acceptance, the source logs `sim_route_accepted run=... asset=TRUCK_004 route=R_B` and emits real synthetic GPS positions along DETOUR_1, DETOUR_2, DETOUR_3 and HW_RECOVERY at the explicit 60 km/h demo assumption. The updated matcher uses `config/reference-segments.rerouting.dev.json`, which includes the connected detour. Delivery tracking changes JOB_9924's planned route to R_B when the matched vehicle actually enters the unique alternative; the reason text records the route change. Actual GPS movement and matched segment IDs are the evidence for the map animation.

The detour has unknown road quality. The app's recommendation costs it with an explicit free-flow prior. The demo shows avoiding an observed poor segment, while uncertainty about the alternative remains visible. If no qualifying recommendation arrives within 30 wall-clock seconds at the junction, the source fails with `sim_reroute_recommendation_timeout`. Check decision-worker startup, topic bindings, permissions and same-run road evidence before restarting. The source never fabricates an acceptance to bypass that failure.

### Upgrade and new variables

Import the updated simulator JSON before publishing. It adds:

| Variable | Value |
| --- | --- |
| `KAFKA_DECISIONS_TOPIC` | `batch-ao_-job-decisions` |
| `KAFKA_CONSUMER_GROUP` | `batch-ao_-simulator-v1` |
| `ROAD_QI_SIM_SPEEDUP` | `1` normally; `10` for an accelerated demo |

Publish one new image and update matcher, passes, scorer and decisions first, then the simulator last. The matching/scoring reference fingerprint changes, so those workers reconstruct retained history under their new configuration. Existing history guards still apply. Keep the normalized history available and check worker startup before starting the source. No new topics are required. The normalizer can use its current image.

Render's backend and the existing frontend already load the detour geometry. Select the new run and JOB_9924, show recommendation R_B, then follow TRUCK_004 onto the detour and show its route-change reason and completed delivery. Preserve the explicit synthetic source label. At normal speed the probe phase takes roughly eight minutes. Speedup 10 compresses that phase to roughly a minute and advances the scenario clock faster than wall time.

### Runtime failure near 1,100 positions

A reproduced timing defect allowed TRUCK_004 to wait at the fork while late road scores were stored without recalculating its recommendation. The decision worker now reevaluates active jobs on accepted RQI updates using the existing vehicle scenario clock. It does not advance that clock to the score timestamp.

Publish this fix and update `road-qi-decisions` first, then `road-qi-simulator`. Environment values and topic bindings stay unchanged. Keep the normalizer, matcher, passes and scorer running on the rerouting release. Expect `sim_waiting_for_route`, then `sim_route_accepted` and continued position progress.

The original `sim_failed type=RuntimeError` alone cannot establish the live cause. The source now also prints its authored error label. A route timeout prints `sim_route_wait_timeout` with received/matching decision counts and the latest recommendation, followed by `sim_reroute_recommendation_timeout`. If it persists, collect those lines and decision-worker logs for the same run. A newer withdrawal supersedes an earlier alternative recommendation.

Verification covers a full offline chain with genuine planner feedback, all three detour matches, no HW_SLOW traversal by TRUCK_004, route adoption and completed delivery, plus superseded and foreign-run decision rejection. Docker build and hosted rollout remain to be checked in Condense.
