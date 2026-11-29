# road-qi environment variable import

Current roles include normalize, match, passes, rqi, decide and simulate. The independent source uses [road-qi-simulator-variables.json](road-qi-simulator-variables.json), including a decisions topic, its own reader group and optional speedup. Import/add declarations before publishing; preserve other role fields in shared application drafts. See [the simulator guide](../../docs/SIMULATOR_RUNBOOK.md) for the fourth-truck rollout order. All source descriptions are under 45 characters and the password stays blank for private entry.

`road-qi-variables.json` follows the sample JSON downloaded from Condense Applications > Add Variables > Import from JSON on 29 November 2026 (IST). It declares fields, not working Kafka credentials. All defaults are intentionally empty.

1. Open the road-qi application editor and choose Add Variables, then Upload JSON.
2. Select `road-qi-variables.json`. Inspect the preview before saving; preserve the built-in title field if the UI includes it. This template does not redefine title.
3. Supply the assigned broker, security protocol, prefix, input/output topics and consumer group in Condense. Topics and group must start with the exact assigned prefix; input and output topics must differ. Create or select authorized topics through the workspace tooling as needed.
4. For SASL protocols, also supply mechanism, username and password. Those fields are optional in the form because non-SASL protocols do not require them; the worker enforces the conditional requirement.
5. Set CA location only if a CA file is available inside the deployed container. DATABASE_URL is not used by this worker.
6. Save the declarations. If Condense requires a new published version to expose them, build/publish the next unused version and select it for the existing road-qi deployment. Verify the fields are present, enter runtime values, then restart/redeploy and inspect logs.

Do not commit populated credentials or a filled-in copy of this template. The file has been checked against the downloaded sample structure and worker settings; the user subsequently confirmed a successful live normalization deployment. Later matcher-specific logs and fetched matched-v2 output confirm the match role works for one live test; continuous/restart verification remains outstanding. See ../../docs/TEAM_HANDOFF.md for names, bindings and evidence.

## New streaming roles

road-qi-variables.json now adds ROAD_QI_STAGE=normalize for the backward-compatible normalizer. road-qi-matching-variables.json has ROAD_QI_STAGE=match; use it for a separate deployment with normalized input, matched output and a different consumer-group base. Templates contain no credentials or assigned values. Preserve existing secrets/title when updating declarations.

The publisher also needs KAFKA_CONTROL_TOPIC in its terminal environment; that variable is not read by either worker. See ../../docs/STREAMING_RUNBOOK.md for the complete four-topic setup, new image publication and live restart acceptance steps.
