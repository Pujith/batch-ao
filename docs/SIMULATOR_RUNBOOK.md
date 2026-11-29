# Continuous simulator deployment

Updated 29 November 2026. The source can run as its own Condense deployment, independent of the IDE. Deployment name `road-qi-simulator`, role `ROAD_QI_STAGE=simulate`, one replica. The existing publisher runs continuously (`cycles=0`) at normal speed (`speedup=1`) using the highway scenario and default run label `road-demo`. Each cycle has a fresh run ID; a process restart also generates a new run ID.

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

Condense's built-in title should be `road-qi-simulator`. In this publisher `KAFKA_INPUT_TOPIC` names the raw-position destination. No consumer group is required. Traffic and copied control events go to evidence partition 0. All three topics must already exist. A missing password in a deployed process reports a configuration error rather than waiting for a terminal prompt.

## Lifecycle and scope

This adds one source deployment alongside five processing workers, with no additional topic. Check the actual workspace connector total against the organizer limit before deployment. Stop the source deployment when the demo is over. Continuous publishing stays subject to topic quotas, retention and the existing workers' replay limits; monitor resource use and errors for longer runs.

The deployed container receives SIGTERM/SIGINT through the normal publisher shutdown path. Successful shutdown marks the active run paused; abrupt termination can leave it without a final control event. Bounded publish failures exit the source; check the Condense deployment status and restart policy if it stops. The IDE lifecycle no longer owns the source process. This deployment is prepared in source and covered by local tests; the image build and live rollout remain to be verified in Condense.
