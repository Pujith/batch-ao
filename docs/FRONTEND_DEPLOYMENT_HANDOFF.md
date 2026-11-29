# Frontend deployment handoff (Vercel)

## Render backend with the Vercel frontend

Use a Render Web Service for the existing continuously running FastAPI/Kafka backend, with repository root as working directory, Python 3.12, build command `pip install -r requirements.txt -r api/requirements.txt` and start command `uvicorn api.main:app --host 0.0.0.0 --port $PORT --workers 1`. Set `BFF_SOURCE=kafka`, the assigned Kafka connection/authentication values, `KAFKA_TOPIC_PREFIX=batch-ao_`, `KAFKA_RQI_TOPIC=batch-ao_-rqi-segments`, `KAFKA_MATCHED_TOPIC=batch-ao_-positions-matched-scoring`, `KAFKA_DECISIONS_TOPIC=batch-ao_-job-decisions` and a dedicated `KAFKA_CONSUMER_GROUP`. Set `BFF_CORS_ORIGINS` to the exact deployed web/mobile origins.

Set `VITE_API_BASE` to the Render HTTPS origin in the Vercel frontend build and redeploy it. This explicit override routes the browser to Render even when the Vercel project also contains a mock API. The backend's Kafka reader and projection use one process. Its Kafka reachability and retained-history rebuild must be verified from the deployed service.

The backend supports running without a frontend build. When `web/dist` exists, FastAPI serves its assets at `/`. When it is absent, `/` responds with API information and supports GET/HEAD, while `/healthz`, `/api/*` and `/docs` remain available. A Python-only Render build needs only the dependency installation above. Configure Render's health check path as `/healthz`; the JSON includes Kafka status separately from process liveness.

Render Free can be used for a short demo but sleeps after 15 minutes without inbound traffic, stopping its Kafka consumer until wakeup. Open the backend before the demo, verify Kafka status and start a fresh run. A running server alone does not establish broker connectivity. Paid continuous operation is an optional deployment choice.


Delivery time-window data flow, exact SLA boundaries, frontend field mappings and demo steps are documented in [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md#delivery-time-window-pipeline). That walkthrough assumes Phase 2 and Phase 3 are deployed at the project owner's request; the status tables below retain their last verified implementation and deployment evidence.

Written 29 November 2026 (IST) for the teammate who will deploy the web dashboard and the driver PWA, working with ChatGPT. Read this file first, then [FRONTEND.md](FRONTEND.md); the Phase 2 pipeline stage is in [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md) and the overall picture in [TEAM_HANDOFF.md](TEAM_HANDOFF.md). Everything here describes the repository as it is; items marked **unverified** have not been tested anywhere.

## 1. What you are deploying

| Deployable | Folder | Type | Where it goes |
| --- | --- | --- | --- |
| Fleet dashboard + mock BFF | `web/`, `shared/`, `api/` | Vite SPA and FastAPI function on the same origin | One Vercel project from repository root |
| Driver app (PWA) | `mobile/` | Static site (same stack, installable) | Optional separate Vercel project |

The pipeline itself (normalize, match, passes, RQI) runs on Condense and is not part of this task. The frontends read the BFF. Mock mode serves labelled synthetic fixtures; Kafka mode reads processed topics and needs the external-reader architecture described below. Do not move pipeline processing into the apps or the BFF.

State at handoff: Phases 1 to 3 are built. Phase 2 now also has a real pipeline stage (code and tests done, **not yet deployed**; the `job-decisions` topic exists and it needs one Condense Transform, see [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md)). Phase 1 is complete and tested end to end (mock data, a file replay of real pipeline output, and a fresh simulator run through the live Condense workers into the BFF and both apps). Phase 2 works on real data only after the `decide` stage is deployed and `KAFKA_DECISIONS_TOPIC` is set; Phase 3 (vehicle health, idle) has no pipeline stage, so it works only against the invented mock fixtures. In Kafka mode, anything without a stage shows "stage not deployed". The user reports that separate web and mock API projects are deployed; the combined root-project configuration below is not yet verified on Vercel. There is no login, no dark mode, no web push and no map tiles, by decision. Hazard and alert stages are not in the pipeline, so those panels honestly say "not deployed".

### Status by phase

| Phase | UI (web and mobile) | Real data today | Remaining |
| --- | --- | --- | --- |
| 1: road quality, hazards | Done | Yes (RQI, vehicles, truth, BFF health), checked live once | Hazard stage (no hazard zones or driver warning), PWA offline test |
| 2: routes, deliveries, alerts | Done | Not yet: `decide` stage built and tested, not deployed | Deploy the stage (one Transform), set `KAFKA_DECISIONS_TOPIC` ([DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md)) |
| 3: health, maintenance, idle | Done | No (mock only) | Pipeline health-join, maintenance and idle stages |
| Deployment | Combined Vercel configuration; BFF Dockerfile untested | Separate web/API deployments reported | Deploy one root project and verify static assets, REST and SSE; Kafka remains separate |

## 2. Rules before you start (important)

- **Never paste credentials into ChatGPT or any chat or ticket:** not `.env`, not Kafka passwords, usernames, brokers, tokens or connection strings. Use `.env.example` names only. If a secret was pasted anywhere, tell the Kafka owner and rotate it.
- Valtech treats project, client and code details as confidential. Check Valtech's policy on sharing this repository's content with an external AI tool before pasting code or logs. Docs and code in this repository contain no secrets, but that does not by itself make sharing allowed.
- Hackathon rules require disclosing AI tools, what they produced and how it was checked. Add an entry to [AI_USAGE.md](AI_USAGE.md) for work done with ChatGPT.
- Do not edit the root `Dockerfile`, root `.dockerignore`, `adapters/`, `core/`, `config/` or `schemas/` for frontend work. They build the working Condense workers.
- The data is synthetic. Keep the on-screen labels ("Mock data, synthetic", "Synthetic scenario via Kafka"). Do not hard-code figures.

## 3. Deploy the dashboard and mock API together

Use one Vercel project rooted at the repository root. Vercel's FastAPI runtime serves the API routes, while Vite builds the dashboard into `web/dist`; the FastAPI static mount serves those assets on the same origin. The browser then requests relative `/api/...` URLs, avoiding cross-origin CORS and API-host configuration.

| Vercel setting | Value |
| --- | --- |
| Root Directory | Repository root (`.`) |
| Framework Preset | FastAPI |
| Python version | 3.12 |
| Node.js version | 22.x |
| Install Command | Default |
| Build Command | Default (runs `[tool.vercel.scripts].build` from `pyproject.toml`) |
| Output Directory | Default for the FastAPI framework |

The Vercel build script runs `npm --prefix web ci && npm --prefix web run build`, using `web/package-lock.json`. Set Node.js 22.x in the project settings. Clear any custom Install Command and Build Command overrides so Vercel installs Python dependencies and runs `[tool.vercel.scripts].build` after installation. `vercel.json` includes `web/dist` in the function bundle, and `[tool.vercel.fastapi.static]` enables CDN promotion for mounted static assets.

When adapting the existing web project, change its Root Directory from `web` to `.` and use the FastAPI preset. Remove any `VITE_API_BASE` override from that project's Production environment; the combined deployment should use same-origin relative URLs. `BFF_SOURCE` already defaults to `mock`, and CORS is not needed for the same-origin dashboard. No deployment environment variables are required for this mock setup.

The API routes are declared before the static mount so `/api/...` continues to reach FastAPI. The dashboard uses hash-based navigation, so no SPA rewrite is required. Preview deployments also serve the frontend and API on the same origin.

The PWA (`mobile/`) can remain a separate Vercel project. If it calls the combined API, set its `VITE_API_BASE` to the combined project's HTTPS origin and add the exact mobile origin to the API's `BFF_CORS_ORIGINS` list. Keep the production web origin in that list too if overriding the API's default.

The `/api/stream` endpoint emits snapshots every two seconds. The browser connects to it on the same origin; the Vercel Function still has a maximum duration, so verify reconnect behavior on the deployed plan. If the duration is too short, use polling or a dedicated streaming service.

## 5. Kafka mode is a later architecture step

Do **not** deploy the current `BFF_SOURCE=kafka` process on Vercel unchanged. Its FastAPI lifespan starts a background Kafka consumer and its `Store` keeps state only in process memory. Vercel can run multiple short-lived function instances; that does not provide a single, continuously running consumer or shared projection.

For Kafka-backed Vercel API responses, run a separate always-on Kafka reader on a host that can reach the broker, and have it maintain a durable read model. Refactor the Vercel API to read that projection rather than starting `KafkaReader` or using the in-memory `Store`. Choose the read-model database and provision the always-on reader before enabling Kafka mode.

Before any service connects to a self-hosted broker from the cloud:

When the Kafka-backed reader is built, it needs these settings (from the earlier BFF design): `BFF_SOURCE=kafka`, `KAFKA_TOPIC_PREFIX=batch-ao_`, `KAFKA_RQI_TOPIC=batch-ao_-rqi-segments`, `KAFKA_MATCHED_TOPIC=batch-ao_-positions-matched-scoring`, and `KAFKA_DECISIONS_TOPIC=batch-ao_-job-decisions` once the Phase 2 `decide` stage is deployed ([DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md)); leave that unset before then. Connection and credential variables stay on the reader host only.

1. Verify the bootstrap endpoint **and every advertised broker address** are routable from the reader host.
2. Do not expose a plaintext Kafka listener to the public internet. Require TLS (`SASL_SSL`), authentication and read-only topic ACLs. The current documented `SASL_PLAINTEXT` setup is not appropriate for an untrusted public network.
3. Restrict access with a firewall and private networking or stable egress allowlisting where available. Vercel Static IPs are paid and provide egress IPs, not a private connection to an arbitrary home network. Secure Compute/private networking has separate plan and network requirements.
4. Keep Kafka credentials only in the reader host's secret manager. The Vercel mock API does not need Kafka credentials.

The existing container image remains an option for a future Kafka-backed BFF hosted outside Vercel; build it from repository root:

```sh
docker build -f api/Dockerfile -t batch-ao-bff .
docker run -p 8000:8000 --env-file <your private env file> batch-ao-bff
```

Its Docker build has not yet been verified.

Phase 2 real data also needs the `decide` stage deployed by the workspace owner (separate from this task, see [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md)); until then the Phase 2 views show "not deployed" in Kafka mode.

### Kafka-hosted deployment gates

1. **Broker reachability (unverified).** The brokers were reached from a development laptop and the Condense IDE, but not from the intended always-on host. Test from that host using the Kafka owner's approved read-only procedure.
2. **Retention.** Topics may expire before the reader rebuilds its projection. Verify retention and ensure the read model's recovery strategy matches it; see [TOPICS_AND_FRONTEND.md](TOPICS_AND_FRONTEND.md).
3. **Fresh data.** The scenario is finite. Vehicles disappear from the "live" list 120 scenario seconds after their last position. To see a live demo, someone must run the publisher (see [SCORING_RUNBOOK.md](SCORING_RUNBOOK.md)) with `KAFKA_EVIDENCE_TOPIC=batch-ao_-road-evidence-v2`.

## 6. Order of work

1. Reconfigure one Vercel project with repository Root Directory (`.`), FastAPI preset, Node 22.x, and no dashboard Build Command override.
2. Remove the web project's `VITE_API_BASE` override, ensure Production is publicly accessible, then deploy the combined project.
3. Verify `/`, `/healthz`, `/api/meta`, `/api/segments`, and `/api/stream` on the same origin using the checklist below.
4. If `mobile` is in scope, keep it separate and configure its API base and exact CORS origin.
5. Treat Kafka mode as a separate follow-up: select a durable read model, run the always-on reader on the other host, then change the API to read that projection.

## 7. Verification checklist

After deploying the combined dashboard and **mock API** (replace the host):

```sh
curl -s https://<site-host>/healthz
curl -s https://<site-host>/api/meta
curl -s https://<site-host>/api/segments
curl -s -m 10 -N https://<site-host>/api/stream
curl -s https://<site-host>/api/jobs | head -c 400   # mock mode returns fixtures; in Kafka mode "available": false until the decide stage and KAFKA_DECISIONS_TOPIC exist
```

Confirm `/healthz` reports `source: mock`, the page and API share one origin, and `/api/stream` returns repeated `snapshot` events before the request ends or reconnects. In a browser, open the dashboard and confirm:

- the source chip clearly labels the content as synthetic mock data;
- REST panels load and the stream reconnects after Vercel closes the bounded function response;
- the driver page installs as an app and shows the offline banner when the network is off (**the PWA offline state and service worker have not been tested yet**).

Kafka connectivity and projection recovery are **not** verified by this mock deployment. Once the always-on reader is configured, run the broker checks from that reader host using the Kafka owner's approved read-only procedure; do not put broker credentials in Vercel's mock API.

## 8. Decision: frontends on Vercel, not Condense

The team decided to deploy the frontends with Vercel and not to test Condense as a frontend host. A throwaway branch `condense-hosting-test` was pushed to the shared repository for that idea; it is unused and must not be merged. Delete it when convenient (`git push origin --delete condense-hosting-test`, a decision for the repository owner). Condense stays the place where the pipeline runs.

## 9. Known issues and gaps

- **Decision needed for the demo:** with `BFF_SOURCE=kafka` only Phase 1 is real and Phases 2 and 3 are empty by design. With `BFF_SOURCE=mock` everything shows but nothing is real, and the apps say so. Do not mix the two without labelling; ask the team which one the demo uses.

- No automated frontend tests; only manual browser checks and `tsc -b` and `vite build`.
- The BFF Dockerfile and the render pass of the Hallmark lint have never been run.
- Kafka mode still uses a single in-memory instance with no database; it must not be enabled on Vercel until the durable projection/reader architecture is implemented.
- Mock-mode data (`BFF_SOURCE=mock`, the default) is invented fixtures and must not be shown as results; its "evidence N min ago" never advances.
- Stopping the mock or Kafka BFF with a normal kill can hang while streams are open; use a force kill locally.
- Untracked/optional files created along the way: `skills-lock.json` and `.claude/` (Hallmark design skill, third-party, MIT). Decide whether to commit them or ignore them.
- Phase 2 and 3 features are not built (see [FRONTEND.md](FRONTEND.md)).

## 10. Rollback

Vercel: promote the previous deployment in the project's Deployments list. Mock mode keeps no state. Kafka bridge rollback and read-model recovery need to be defined before that architecture is deployed.

## 11. Suggested starting prompt for ChatGPT

"I am deploying a React/Vite dashboard (`web/`), a React/Vite PWA (`mobile/`) and a FastAPI BFF (`api/`) from one repository. Read `docs/FRONTEND_DEPLOYMENT_HANDOFF.md`, `docs/FRONTEND.md`, `DESIGN.md` and `docs/TOPICS_AND_FRONTEND.md`. Deploy the web app and mock-mode FastAPI function to Vercel, then plan Kafka mode around an always-on reader and durable projection. Do not ask for or accept credentials. State what is unverified instead of guessing."
