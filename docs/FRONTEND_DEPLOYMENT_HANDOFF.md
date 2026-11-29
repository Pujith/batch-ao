# Frontend deployment handoff (Vercel)

## Render backend with the Vercel frontend

Use a Render Web Service for the existing continuously running FastAPI/Kafka backend, with repository root as working directory, Python 3.12, build command `pip install -r requirements.txt -r api/requirements.txt` and start command `uvicorn api.main:app --host 0.0.0.0 --port $PORT --workers 1`. Set `BFF_SOURCE=kafka`, the assigned Kafka connection/authentication values, `KAFKA_TOPIC_PREFIX=batch-ao_`, `KAFKA_RQI_TOPIC=batch-ao_-rqi-segments`, `KAFKA_MATCHED_TOPIC=batch-ao_-positions-matched-scoring`, `KAFKA_DECISIONS_TOPIC=batch-ao_-job-decisions` and a dedicated `KAFKA_CONSUMER_GROUP`. Set `BFF_CORS_ORIGINS` to the exact deployed web/mobile origins.

The frontend defaults to the Render HTTPS origin in `shared/src/api.ts`; set `VITE_API_BASE` in the Vercel frontend build only if that origin changes, then redeploy. The backend's Kafka reader and projection use one process. Its Kafka reachability and retained-history rebuild must be verified from the deployed service.

The backend supports running without a frontend build. When `web/dist` exists, FastAPI serves its assets at `/`. When it is absent, `/` responds with API information and supports GET/HEAD, while `/healthz`, `/api/*` and `/docs` remain available. A Python-only Render build needs only the dependency installation above. Configure Render's health check path as `/healthz`; the JSON includes Kafka status separately from process liveness.

Render Free can be used for a short demo but sleeps after 15 minutes without inbound traffic, stopping its Kafka consumer until wakeup. Open the backend before the demo, verify Kafka status and start a fresh run. A running server alone does not establish broker connectivity. Paid continuous operation is an optional deployment choice.


Delivery time-window data flow, exact SLA boundaries, frontend field mappings and demo steps are documented in [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md#delivery-time-window-pipeline). That walkthrough assumes Phase 2 and Phase 3 are deployed at the project owner's request; the status tables below retain their last verified implementation and deployment evidence.

Written 29 November 2026 (IST) for the teammate who will deploy the web dashboard and the driver PWA, working with ChatGPT. Read this file first, then [FRONTEND.md](FRONTEND.md); the Phase 2 pipeline stage is in [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md) and the overall picture in [TEAM_HANDOFF.md](TEAM_HANDOFF.md). Everything here describes the repository as it is; items marked **unverified** have not been tested anywhere.

## 1. What you are deploying

| Deployable | Folder | Type | Where it goes |
| --- | --- | --- | --- |
| Fleet dashboard | `web/`, `shared/` | Standalone Vite SPA | Vercel project rooted at `web/`, including source files from `shared/` |
| BFF API | `api/` and its dependencies | FastAPI HTTP API | Separate public API deployment; use an always-on host for Kafka mode |
| Driver app (PWA) | `mobile/` | Static site (same stack, installable) | Optional separate Vercel project |

The pipeline itself (normalize, match, passes, RQI) runs on Condense and is not part of this task. The frontends read the BFF. Mock mode serves labelled synthetic fixtures; Kafka mode reads processed topics and needs the external-reader architecture described below. Do not move pipeline processing into the apps or the BFF.

State at handoff: Phases 1 to 3 are built. Phase 2 now also has a real pipeline stage (code and tests done, **not yet deployed**; the `job-decisions` topic exists and it needs one Condense Transform, see [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md)). Phase 1 is complete and tested end to end (mock data, a file replay of real pipeline output, and a fresh simulator run through the live Condense workers into the BFF and both apps). Phase 2 works on real data only after the `decide` stage is deployed and `KAFKA_DECISIONS_TOPIC` is set; Phase 3 (vehicle health, idle) has no pipeline stage, so it works only against the invented mock fixtures. In Kafka mode, anything without a stage shows "stage not deployed". The user chose separate web and API deployments; the standalone Vite configuration below has not yet been verified on Vercel. There is no login, no dark mode, no web push and no map tiles, by decision. Hazard and alert stages are not in the pipeline, so those panels honestly say "not deployed".

### Status by phase

| Phase | UI (web and mobile) | Real data today | Remaining |
| --- | --- | --- | --- |
| 1: road quality, hazards | Done | Yes (RQI, vehicles, truth, BFF health), checked live once | Hazard stage (no hazard zones or driver warning), PWA offline test |
| 2: routes, deliveries, alerts | Done | Not yet: `decide` stage built and tested, not deployed | Deploy the stage (one Transform), set `KAFKA_DECISIONS_TOPIC` ([DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md)) |
| 3: health, maintenance, idle | Done | No (mock only) | Pipeline health-join, maintenance and idle stages |
| Deployment | Standalone Vite web project and separate API | Separate web/API deployments reported | Verify the web build, cross-origin REST/SSE, and API CORS; Kafka needs an always-on host |

## 2. Rules before you start (important)

- **Never paste credentials into ChatGPT or any chat or ticket:** not `.env`, not Kafka passwords, usernames, brokers, tokens or connection strings. Use `.env.example` names only. If a secret was pasted anywhere, tell the Kafka owner and rotate it.
- Valtech treats project, client and code details as confidential. Check Valtech's policy on sharing this repository's content with an external AI tool before pasting code or logs. Docs and code in this repository contain no secrets, but that does not by itself make sharing allowed.
- Hackathon rules require disclosing AI tools, what they produced and how it was checked. Add an entry to [AI_USAGE.md](AI_USAGE.md) for work done with ChatGPT.
- Do not edit the root `Dockerfile`, root `.dockerignore`, `adapters/`, `core/`, `config/` or `schemas/` for frontend work. They build the working Condense workers.
- The data is synthetic. Keep the on-screen labels ("Mock data, synthetic", "Synthetic scenario via Kafka"). Do not hard-code figures.

## 3. Deploy the web dashboard separately

Keep the API as a separate project with its own public HTTPS endpoint. Deploy the Vite dashboard as a static Vercel project:

| Vercel setting | Value |
| --- | --- |
| Root Directory | `web` |
| Framework Preset | Vite |
| Install Command | Default (`npm install` / lockfile-based install) |
| Build Command | `npm run build` |
| Output Directory | `dist` |
| Include source files outside Root Directory | Enabled (the app imports `../shared`) |

The web project must include the sibling `shared/` source when building. Do not use the FastAPI preset or configure the API function in this project. The API project remains rooted at the repository root with the FastAPI preset; it no longer builds or bundles `web/dist`.

The production frontend defaults to the public Render API origin supplied by the owner (`https://road-qi-backend.onrender.com`). `VITE_API_BASE` can override it at build time if the API URL changes. Local development keeps using the Vite `/api` proxy. Configure `BFF_CORS_ORIGINS` on the API deployment with the exact production web origin (and any preview/mobile origins that need access). Redeploy the web project after changing `VITE_API_BASE`; Vite embeds it in the static build.

The dashboard uses hash-based navigation, so no SPA rewrite is required. The `/api/stream` EventSource connects cross-origin to the API and reconnects if a serverless API function closes the stream; verify this behavior on the deployed plan.

The PWA (`mobile/`) may remain a separate Vercel project. It uses the same API base default; add its exact origin to the API's `BFF_CORS_ORIGINS` if it is hosted on another origin.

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

1. Keep the API in its separate project and verify its public `/healthz`, `/api/segments`, and `/api/stream` endpoints.
2. Set the API's `BFF_CORS_ORIGINS` to the exact production web origin.
3. Configure the web Vercel project with Root Directory `web`, Vite preset, output directory `dist`, and outside-root source inclusion for `shared/`.
4. Use the default API origin in `shared/src/api.ts`, or set `VITE_API_BASE` for the web project's Production environment, then deploy.
5. Verify cross-origin REST and SSE requests in the browser. If `mobile` is in scope, configure its API base and exact CORS origin separately.
6. Keep Kafka mode on an always-on host with durable projection; Vercel serverless functions cannot reliably run the current background consumer.

## 7. Verification checklist

After deploying the standalone dashboard and API (replace both hosts):

```sh
curl -s https://<api-host>/healthz
curl -s https://<api-host>/api/meta
curl -s https://<api-host>/api/segments
curl -s -m 10 -N https://<api-host>/api/stream
```

Confirm the web page is served by the frontend host, requests target the API host, API responses include CORS headers for the exact frontend origin, and `/api/stream` returns repeated `snapshot` events before the request ends or reconnects. In a browser, open the dashboard and confirm:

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

"I am deploying a React/Vite dashboard (`web/`) and a FastAPI BFF (`api/`) as separate public services from one repository. Read `docs/FRONTEND_DEPLOYMENT_HANDOFF.md`, `docs/FRONTEND.md`, `DESIGN.md` and `docs/TOPICS_AND_FRONTEND.md`. Deploy the Vite app from Root Directory `web`, point it to the public API origin, and configure exact API CORS origins. Do not ask for or accept credentials. State what is unverified instead of guessing."
