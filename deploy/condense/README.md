# road-qi environment variable import

`road-qi-variables.json` follows the sample JSON downloaded from Condense Applications > Add Variables > Import from JSON on 29 November 2026 (IST). It declares fields, not working Kafka credentials. All defaults are intentionally empty.

1. Open the road-qi application editor and choose Add Variables, then Upload JSON.
2. Select `road-qi-variables.json`. Inspect the preview before saving; preserve the built-in title field if the UI includes it. This template does not redefine title.
3. Supply the assigned broker, security protocol, prefix, input/output topics and consumer group in Condense. Topics and group must start with the exact assigned prefix; input and output topics must differ. Create or select authorized topics through the workspace tooling as needed.
4. For SASL protocols, also supply mechanism, username and password. Those fields are optional in the form because non-SASL protocols do not require them; the worker enforces the conditional requirement.
5. Set CA location only if a CA file is available inside the deployed container. DATABASE_URL is not used by this worker.
6. Save the declarations. If Condense requires a new published version to expose them, build/publish 0.0.2 and select that version for the existing road-qi deployment. Verify the fields are present, enter runtime values, then restart/redeploy and inspect logs.

Do not commit populated credentials or a filled-in copy of this template. The file has been checked against the downloaded sample structure and worker settings; a successful live import and deployment remain to be verified.
