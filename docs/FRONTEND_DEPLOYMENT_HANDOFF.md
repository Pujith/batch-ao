# Frontend deployment handoff (Vercel)

Delivery time-window data flow, exact SLA boundaries, frontend field mappings and demo steps are documented in [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md#delivery-time-window-pipeline). That walkthrough assumes Phase 2 and Phase 3 are deployed at the project owner's request; the status tables below retain their last verified implementation and deployment evidence.

Written 29 November 2026 (IST) for the teammate who will deploy the web dashboard and the driver PWA, working with ChatGPT. Read this file first, then [FRONTEND.md](FRONTEND.md); the Phase 2 pipeline stage is in [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md) and the overall picture in [TEAM_HANDOFF.md](TEAM_HANDOFF.md). Everything here describes the repository as it is; items marked **unverified** have not been tested anywhere.

## 1. What you are deploying

| Deployable | Folder | Type | Where it goes |
| --- | --- | --- | --- |
| Fleet manager dashboard | `web/` | Static site (React + TypeScript + Vite) | Vercel project 1 |
| Driver app (PWA) | `mobile/` | Static site (same stack, installable) | Vercel project 2 |
| BFF (REST + Server-Sent Events) | `api/` | FastAPI Vercel Function in mock mode; Kafka mode needs an external reader and durable read model | Vercel project 3 for mock mode |

The pipeline itself (normalize, match, passes, RQI) runs on Condense and is not part of this task. The frontends read the BFF. Mock mode serves labelled synthetic fixtures; Kafka mode reads processed topics and needs the external-reader architecture described below. Do not move pipeline processing into the apps or the BFF.

State at handoff: Phases 1 to 3 are built. Phase 2 now also has a real pipeline stage (code and tests done, **not yet deployed**; the `job-decisions` topic exists and it needs one Condense Transform, see [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md)). Phase 1 is complete and tested end to end (mock data, a file replay of real pipeline output, and a fresh simulator run through the live Condense workers into the BFF and both apps). Phase 2 works on real data only after the `decide` stage is deployed and `KAFKA_DECISIONS_TOPIC` is set; Phase 3 (vehicle health, idle) has no pipeline stage, so it works only against the invented mock fixtures. In Kafka mode, anything without a stage shows "stage not deployed". No hosted deployment exists yet. The repository now has unverified Vercel configuration for the mock API; no hosted build or deployment has been tested. There is no login, no dark mode, no web push and no map tiles, by decision. Hazard and alert stages are not in the pipeline, so those panels honestly say "not deployed".

### Status by phase

| Phase | UI (web and mobile) | Real data today | Remaining |
| --- | --- | --- | --- |
| 1: road quality, hazards | Done | Yes (RQI, vehicles, truth, BFF health), checked live once | Hazard stage (no hazard zones or driver warning), PWA offline test |
| 2: routes, deliveries, alerts | Done | Not yet: `decide` stage built and tested, not deployed | Deploy the stage (one Transform), set `KAFKA_DECISIONS_TOPIC` ([DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md)) |
| 3: health, maintenance, idle | Done | No (mock only) | Pipeline health-join, maintenance and idle stages |
| Deployment | Docs, config and untested BFF Dockerfile | None | Choose BFF host, Vercel projects, broker reachability and TLS question, checklist |

## 2. Rules before you start (important)

- **Never paste credentials into ChatGPT or any chat or ticket:** not `.env`, not Kafka passwords, usernames, brokers, tokens or connection strings. Use `.env.example` names only. If a secret was pasted anywhere, tell the Kafka owner and rotate it.
- Valtech treats project, client and code details as confidential. Check Valtech's policy on sharing this repository's content with an external AI tool before pasting code or logs. Docs and code in this repository contain no secrets, but that does not by itself make sharing allowed.
- Hackathon rules require disclosing AI tools, what they produced and how it was checked. Add an entry to [AI_USAGE.md](AI_USAGE.md) for work done with ChatGPT.
- Do not edit the root `Dockerfile`, root `.dockerignore`, `adapters/`, `core/`, `config/` or `schemas/` for frontend work. They build the working Condense workers.
- The data is synthetic. Keep the on-screen labels ("Mock data, synthetic", "Synthetic scenario via Kafka"). Do not hard-code figures.

## 3. Deploy the two frontends to Vercel

Create two Vercel projects from the same GitHub repository, one for each folder. Settings per project:

| Setting | `web` project | `mobile` project |
| --- | --- | --- |
| Root Directory | `web` | `mobile` |
| Framework Preset | Vite | Vite |
| Install Command | `npm install` (or `npm ci`) | same |
| Build Command | `npm run build` | same |
| Output Directory | `dist` | `dist` |
| Node.js version | 22.x | 22.x |
| API origin | Hard-coded production default; optional `VITE_API_BASE` override | same |

Notes:

1. **The apps import `../shared`.** Both need files outside their Root Directory at build time. In Project Settings under Build and Deployment, the Root Directory section has an option to include source files outside the Root Directory in the build step; keep it enabled (**unverified** against the current Vercel UI, check the exact wording). If a build fails with `Failed to resolve import "@shared/..."`, this setting is the first suspect.
2. The web bundle defaults to the production API origin in `shared/src/api.ts`, so Production needs no `VITE_API_BASE` variable. The optional `VITE_API_BASE` override is baked into the bundle at build time and is public; use an HTTPS origin without a trailing slash or path. Leave it empty locally.
3. **HTTPS is mandatory end to end.** The Vercel pages are HTTPS, so browsers block calls to an `http://` BFF (mixed content). The BFF must be served over HTTPS.
4. No `vercel.json` is needed: the apps use hash and query-string state, not client-side routes. If you later add routes, add an SPA rewrite.
5. The PWA's service worker (`mobile/public/sw.js`) is registered only in production builds and needs HTTPS, which Vercel provides. Test installability on the deployed URL: `/manifest.webmanifest` should load and the browser should offer to install. The driver is selected with `?vehicle=TRUCK_001`.
6. Preview deployments get different URLs. The BFF only accepts origins listed in `BFF_CORS_ORIGINS`, so previews will show connection errors unless their exact origin is added. Prefer testing on the production domains.
7. Do not proxy the API through Vercel rewrites for the stream. The SSE connection is long-lived and proxies can cut it (the client does reconnect, but this was not tested on Vercel). Calling the BFF origin directly with CORS is the tested design.

## 4. Deploy the mock API to Vercel

Vercel supports FastAPI through its Python runtime. The API project uses the repository root so its entrypoint can import shared packages and read the bundled config/scenario files.

Create a third Vercel project from this repository:

| Setting | Value |
| --- | --- |
| Root Directory | repository root (`.`) |
| Framework Preset | FastAPI (auto-detected) |
| Python version | 3.12 |
| Production defaults | `BFF_SOURCE=mock`; CORS allows `https://batch-ao-7khc.vercel.app` |

`pyproject.toml` declares the `api.main:app` entrypoint and the required FastAPI/Uvicorn dependencies; Vercel installs project dependencies from this manifest. `.python-version` selects Python 3.12, and root `vercel.json` includes the shared Python modules and runtime data in the function bundle. Keep the API project's Root Directory at the repository root so these files and the `api` package are available. Leave Vercel's Install Command at its default so the Python builder installs the project dependencies. Production requires no environment variables: mock mode and the production web CORS origin have code defaults. Set `BFF_CORS_ORIGINS` only when adding preview or mobile origins, and set `VITE_API_BASE` only to override the hard-coded production API origin. Update the defaults in `shared/src/api.ts` and `api/main.py` if either production domain changes.

For the `web` project, no `VITE_API_BASE` setting is needed for Production; the hard-coded production origin is used automatically. Use the optional override only for a different API origin, and keep it public with no credentials.

The existing `/api/stream` emits snapshots every two seconds and the frontend reconnects when a stream closes. Vercel Functions have a maximum duration, so this is a reconnecting stream, not a permanent process. Confirm the stream and reconnection behavior on a deployment; if the plan's function duration is too short, switch the frontend to polling or a dedicated streaming service.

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

1. Deploy the mock API Vercel project and check `/healthz`, `/api/meta` and `/api/metrics`.
2. Create the `web` Vercel project with `VITE_API_BASE` set to the API's HTTPS origin.
3. Add the exact web origin to the API project's `BFF_CORS_ORIGINS` and redeploy the API.
4. Verify REST, CORS and the reconnecting SSE stream using the checklist below.
5. Repeat for `mobile` if it is in scope.
6. Treat Kafka mode as a separate follow-up: select a durable read model, run the always-on reader on the other host, then change the API to read that projection.

## 7. Verification checklist

After deploying the **mock API** (replace the host):

```sh
curl -s https://<api-host>/healthz
curl -s https://<api-host>/api/meta
curl -s https://<api-host>/api/metrics
curl -s -D - -o /dev/null -H 'Origin: https://<web-origin>' https://<api-host>/api/metrics
curl -s -m 10 -N https://<api-host>/api/stream
curl -s https://<api-host>/api/jobs | head -c 400   # mock mode returns fixtures; in Kafka mode "available": false until the decide stage and KAFKA_DECISIONS_TOPIC exist
```

Confirm `/healthz` reports `source: mock`, the CORS response allows only the configured site origin, and `/api/stream` returns repeated `snapshot` events before the request ends or reconnects. In a browser, open the dashboard and confirm:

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
