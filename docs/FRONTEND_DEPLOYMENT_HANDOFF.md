# Frontend deployment handoff (Vercel)

Written 29 November 2026 (IST) for the teammate who will deploy the web dashboard and the driver PWA, working with ChatGPT. Read this file first, then [FRONTEND.md](FRONTEND.md); the Phase 2 pipeline stage is in [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md) and the overall picture in [TEAM_HANDOFF.md](TEAM_HANDOFF.md). Everything here describes the repository as it is; items marked **unverified** have not been tested anywhere.

## 1. What you are deploying

| Deployable | Folder | Type | Where it goes |
| --- | --- | --- | --- |
| Fleet manager dashboard | `web/` | Static site (React + TypeScript + Vite) | Vercel project 1 |
| Driver app (PWA) | `mobile/` | Static site (same stack, installable) | Vercel project 2 |
| BFF (REST + Server-Sent Events) | `api/` | Long-running Python service | **Not Vercel**, see section 4 |

The pipeline itself (normalize, match, passes, RQI) runs on Condense and is not part of this task. The two frontends only read the BFF; the BFF only reads two Kafka topics. Do not move any processing into the apps or the BFF.

State at handoff: Phases 1 to 3 are built. Phase 2 now also has a real pipeline stage (code and tests done, **not yet deployed**; it needs two new topics and a Condense Transform, see [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md)). Phase 1 is complete and tested end to end (mock data, a file replay of real pipeline output, and a fresh simulator run through the live Condense workers into the BFF and both apps). Phase 2 works on real data only after the `decide` stage is deployed and `KAFKA_DECISIONS_TOPIC` is set; Phase 3 (vehicle health, idle) has no pipeline stage, so it works only against the invented mock fixtures. In Kafka mode, anything without a stage shows "stage not deployed". No hosted deployment exists yet. There is no login, no dark mode, no web push and no map tiles, by decision. Hazard and alert stages are not in the pipeline, so those panels honestly say "not deployed".

### Status by phase

| Phase | UI (web and mobile) | Real data today | Remaining |
| --- | --- | --- | --- |
| 1: road quality, hazards | Done | Yes (RQI, vehicles, truth, BFF health), checked live once | Hazard stage (no hazard zones or driver warning), PWA offline test |
| 2: routes, deliveries, alerts | Done | Not yet: `decide` stage built and tested, not deployed | Create two topics, deploy the stage, set `KAFKA_DECISIONS_TOPIC` ([DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md)) |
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
| Environment variable | `VITE_API_BASE` = the BFF's public HTTPS origin | same |

Notes:

1. **The apps import `../shared`.** Both need files outside their Root Directory at build time. In Project Settings under Build and Deployment, the Root Directory section has an option to include source files outside the Root Directory in the build step; keep it enabled (**unverified** against the current Vercel UI, check the exact wording). If a build fails with `Failed to resolve import "@shared/..."`, this setting is the first suspect.
2. **`VITE_API_BASE`** is baked into the bundle at build time and is public. Use the BFF origin without a trailing slash and without a path, for example `https://bff.example.com`. Set it for Production and Preview, then redeploy; changing it requires a new build. Leave it empty locally.
3. **HTTPS is mandatory end to end.** The Vercel pages are HTTPS, so browsers block calls to an `http://` BFF (mixed content). The BFF must be served over HTTPS.
4. No `vercel.json` is needed: the apps use hash and query-string state, not client-side routes. If you later add routes, add an SPA rewrite.
5. The PWA's service worker (`mobile/public/sw.js`) is registered only in production builds and needs HTTPS, which Vercel provides. Test installability on the deployed URL: `/manifest.webmanifest` should load and the browser should offer to install. The driver is selected with `?vehicle=TRUCK_001`.
6. Preview deployments get different URLs. The BFF only accepts origins listed in `BFF_CORS_ORIGINS`, so previews will show connection errors unless their exact origin is added. Prefer testing on the production domains.
7. Do not proxy the API through Vercel rewrites for the stream. The SSE connection is long-lived and proxies can cut it (the client does reconnect, but this was not tested on Vercel). Calling the BFF origin directly with CORS is the tested design.

## 4. Where the BFF must run

Vercel Functions are short-lived and stateless. The BFF is a long-running Kafka consumer that holds its state in memory, streams SSE, and must run as **one instance**. It therefore cannot be a Vercel Function. Run it as a container (or process) on a host that:

- stays running all the time (no sleep-on-idle plan: a restart replays the topics and takes time, and sleeping hosts drop the stream);
- gives a public HTTPS URL and keeps SSE connections open (allow long responses; the client reconnects automatically after a drop);
- can reach the Kafka brokers (see the gates below);
- provides a secret store for the Kafka variables.

Use any container host the team has access to. Which one is **an open decision** (Condense is not being used for hosting, see section 7).

Build the image from the repository root (the file is **untested**: Docker was not available when it was written):

```sh
docker build -f api/Dockerfile -t batch-ao-bff .
docker run -p 8000:8000 --env-file <your private env file> batch-ao-bff
```

It uses `api/Dockerfile.dockerignore` instead of the root allow-list. Without Docker the same service runs with:

```sh
BFF_SOURCE=kafka uv run --no-project --python 3.12 --with-requirements requirements.txt --with-requirements api/requirements.txt uvicorn api.main:app --host 0.0.0.0 --port 8000
```

Runtime environment (set in the host's secret manager, never in the image or repository). Ask the Kafka owner for the values:

| Variable | Value |
| --- | --- |
| `BFF_SOURCE` | `kafka` |
| `BFF_CORS_ORIGINS` | the two exact Vercel origins, comma separated, for example `https://web-x.vercel.app,https://mobile-x.vercel.app` (no trailing slash, no wildcard) |
| `KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_SECURITY_PROTOCOL`, `KAFKA_SASL_MECHANISM`, `KAFKA_SASL_USERNAME`, `KAFKA_SASL_PASSWORD` | assigned connection settings (client spelling `SCRAM-SHA-512`) |
| `KAFKA_TOPIC_PREFIX` | `batch-ao_` |
| `KAFKA_RQI_TOPIC` | `batch-ao_-rqi-segments` |
| `KAFKA_MATCHED_TOPIC` | `batch-ao_-positions-matched-scoring` |
| `KAFKA_CONSUMER_GROUP` | `batch-ao_-dashboard-v1` (a label only; the BFF never commits offsets) |
| `KAFKA_DECISIONS_TOPIC` | `batch-ao_-job-decisions` once the Phase 2 `decide` stage is deployed ([DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md)); leave unset before that |

### Gates to clear before the BFF can work from a hosted environment

1. **Broker reachability (unverified).** The brokers were reached from a development laptop and the Condense IDE. Nobody has shown they accept connections from an external cloud host. Test from the target host before building anything else, with the read-only check in section 6.
2. **Unencrypted link.** The connection uses `SASL_PLAINTEXT`, so credentials and data cross the network unencrypted. Ask the organizers or the Kafka owner whether a TLS listener (`SASL_SSL`) exists and whether access is limited by IP. Do not expose the link beyond what the owner approves. The hackathon rules say the cluster is for hackathon use only, with no sensitive data, no guarantees, and possible throttling.
3. **Retention.** Topics default to 30 minutes unless extended. The BFF rebuilds from retained history; with short retention the dashboard may show unknown until a fresh run is published. See [TOPICS_AND_FRONTEND.md](TOPICS_AND_FRONTEND.md).
4. **Fresh data.** The scenario is finite. Vehicles disappear from the "live" list 120 scenario seconds after their last position. To see a live demo, someone must run the publisher (see [SCORING_RUNBOOK.md](SCORING_RUNBOOK.md)) with `KAFKA_EVIDENCE_TOPIC=batch-ao_-road-evidence-v2`.

## 5. Order of work

1. Confirm the BFF host and clear gate 1 and 2 above (ask the Kafka owner). Phase 2 real data also needs the `decide` stage deployed by the workspace owner (separate from this task, see [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md)); until then the Phase 2 views show "not deployed" in Kafka mode.
2. Deploy the BFF there; check `/healthz` and `/api/metrics`.
3. Create the `web` Vercel project with `VITE_API_BASE` set; deploy; add its origin to `BFF_CORS_ORIGINS`; redeploy the BFF.
4. Repeat for `mobile`.
5. Run the checklist below.

## 6. Verification checklist

Read-only broker check (run by the person who holds the credentials, in their own terminal; prints topic names and offsets only):

```sh
uv run --no-project --python 3.12 --with-requirements requirements.txt python - <<'PY'
import os
from confluent_kafka import Consumer, TopicPartition
from adapters.condense.kafka_config import connection_settings
c = Consumer({**connection_settings(os.environ), 'group.id': 'batch-ao_-dashboard-v1', 'enable.auto.commit': False})
md = c.list_topics(timeout=15)
for t in sorted(md.topics):
    if t.startswith('batch-ao_'):
        print(t, [(p, *c.get_watermark_offsets(TopicPartition(t, p), timeout=10)) for p in sorted(md.topics[t].partitions)])
c.close()
PY
```

After deployment (replace the host):

```sh
curl -s https://<bff-host>/healthz                      # expect "kafka_connected": true
curl -s https://<bff-host>/api/metrics | head -c 600    # meta.kafka.applied counts should grow; dropped should stay empty
curl -s -D - -o /dev/null -H 'Origin: https://<web-origin>' https://<bff-host>/api/metrics | grep -i access-control
curl -s -m 5 -N https://<bff-host>/api/stream | head -3 # expect "event: snapshot"
curl -s https://<bff-host>/api/jobs | head -c 400        # "available": false until the decide stage and KAFKA_DECISIONS_TOPIC exist
```

In a browser, open the dashboard and the driver app and confirm:

- the source chip reads "Synthetic scenario via Kafka" (not "Mock data");
- HW_SLOW shows poor, HW_RECOVERY good, HW_APPROACH unknown, after a fresh publisher run;
- the hazard, delivery, maintenance and idle tiles say "not deployed", not zero (Kafka mode);
- stopping the BFF turns the stream chip to "Reconnecting" within about 10 seconds, with a banner, and restarting it recovers;
- the driver page installs as an app and shows the offline banner when the network is off (**the PWA offline state and service worker have not been tested yet**).

## 7. Decision: frontends on Vercel, not Condense

The team decided to deploy the frontends with Vercel and not to test Condense as a frontend host. A throwaway branch `condense-hosting-test` was pushed to the shared repository for that idea; it is unused and must not be merged. Delete it when convenient (`git push origin --delete condense-hosting-test`, a decision for the repository owner). Condense stays the place where the pipeline runs.

## 8. Known issues and gaps

- **Decision needed for the demo:** with `BFF_SOURCE=kafka` only Phase 1 is real and Phases 2 and 3 are empty by design. With `BFF_SOURCE=mock` everything shows but nothing is real, and the apps say so. Do not mix the two without labelling; ask the team which one the demo uses.

- No automated frontend tests; only manual browser checks and `tsc -b` and `vite build`.
- The BFF Dockerfile and the render pass of the Hallmark lint have never been run.
- The BFF is a single in-memory instance with no database; a restart replays the topics.
- Mock-mode data (`BFF_SOURCE=mock`, the default) is invented fixtures and must not be shown as results; its "evidence N min ago" never advances.
- Stopping the mock or Kafka BFF with a normal kill can hang while streams are open; use a force kill locally.
- Untracked/optional files created along the way: `skills-lock.json` and `.claude/` (Hallmark design skill, third-party, MIT). Decide whether to commit them or ignore them.
- Phase 2 and 3 features are not built (see [FRONTEND.md](FRONTEND.md)).

## 9. Rollback

Vercel: promote the previous deployment in the project's Deployments list. BFF: redeploy the previous image or commit; it keeps no state, and no Kafka offsets are committed, so rollback needs no data repair. Nothing in this work writes to Kafka.

## 10. Suggested starting prompt for ChatGPT

"I am deploying a React/Vite dashboard (`web/`), a React/Vite PWA (`mobile/`) and a FastAPI BFF (`api/`) from one repository. Read `docs/FRONTEND_DEPLOYMENT_HANDOFF.md`, `docs/FRONTEND.md`, `DESIGN.md` and `docs/TOPICS_AND_FRONTEND.md`. Help me create the two Vercel projects, host the BFF as a long-running container with HTTPS, and verify the checklist. Do not ask for or accept credentials. Do not change `core/`, `adapters/`, `config/`, `schemas/` or the root Dockerfile. State what is unverified instead of guessing."
