# Frontend and backend deployment handoff

Updated 29 November 2026 (IST). The React frontend is hosted on Vercel and the FastAPI Kafka reader on Render. Render `/healthz` and `/api/meta` have been independently checked with source kafka, connected true, has_data true and fresh records. The latest fourth-truck diversion has offline proof and awaits image rollout and browser rehearsal.

## Render backend

Create a Web Service linked to this repository and main, with repository root as working directory.

| Setting | Value |
| --- | --- |
| Python | 3.12; observed deployment uses PYTHON_VERSION=3.12.8 |
| Build | `pip install -r requirements.txt -r api/requirements.txt` |
| Start | `uvicorn api.main:app --host 0.0.0.0 --port $PORT --workers 1` |
| Health check | `/healthz` |
| Backend origin | `https://road-qi-backend.onrender.com` |

Set these nonsecret bindings in the backend environment. Supply assigned Kafka connection and authentication values privately on Render.

```dotenv
BFF_SOURCE=kafka
KAFKA_TOPIC_PREFIX=batch-ao_
KAFKA_RQI_TOPIC=batch-ao_-rqi-segments
KAFKA_MATCHED_TOPIC=batch-ao_-positions-matched-scoring
KAFKA_DECISIONS_TOPIC=batch-ao_-job-decisions
KAFKA_CONSUMER_GROUP=batch-ao_-dashboard-v1
BFF_CORS_ORIGINS=https://YOUR-WEB-ORIGIN,https://YOUR-MOBILE-ORIGIN
```

Replace the origin placeholders with exact HTTPS origins, no trailing slash. The Kafka consumer/projection lives in one process; keep one Uvicorn worker/instance. Bootstrap and every advertised broker must be reachable. Keep credentials off the frontend and use the organizer-approved connection/access settings.

The API runs without web/dist. Its root returns an API information response if a frontend bundle is absent; health and API routes remain available. If web/dist exists, static assets can be served after API routes. Python-only Render builds do not need an npm build.

Render Free sleeps after 15 minutes without inbound traffic, pausing Kafka consumption. Open the backend and confirm connectivity/data before presenting. A paid continuous instance is an optional owner decision. Memory projections rebuild from retained topics after restart; there is no durable database. A healthy process response alone does not prove Kafka data is arriving.

## Vercel dashboard and driver PWA

Use separate Vite projects for web and mobile.

| Setting | Dashboard | Driver PWA |
| --- | --- | --- |
| Root Directory | web | mobile |
| Framework | Vite | Vite |
| Install | npm ci | npm ci |
| Build | npm run build | npm run build |
| Output | dist | dist |
| Node | 22.x | 22.x |
| API origin override | VITE_API_BASE=https://road-qi-backend.onrender.com | Same |

Both projects import ../shared; enable inclusion of source files outside the root directory. The current shared client already defaults to the Render origin. VITE_API_BASE overrides it and requires a new frontend build. Never place Kafka variables or secrets in public Vite settings.

The API must allow the actual dashboard and mobile origins through BFF_CORS_ORIGINS. Preview URLs need their own allowed origins if used. The browser calls the Render API directly for REST/SSE. Hash-based dashboard navigation needs no SPA rewrite. Driver selection uses ?vehicle=TRUCK_004, for example. Test PWA installation and offline behavior on the deployed HTTPS URL; they remain verification gates.

## Live feed and built-in demo

Normal frontend requests use live backend data. The Try demo toggle adds ?demo=1, asking the API for built-in synthetic fixtures per request even on a Kafka backend. Exit demo removes that override. Built-in fixtures demonstrate all UI panels independently of the Condense source.

For the actual rerouting demonstration, use Exit demo and the new Kafka run. The independent Condense source sends three probes, then follows a same-run R_B recommendation for TRUCK_004. Render projects matched detour positions and delivery route changes. See [SIMULATOR_RUNBOOK.md](SIMULATOR_RUNBOOK.md) and [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md). Health, idle, maintenance and hazard inference remain unavailable in Kafka mode; fixtures do not establish those deployed stages.

## Verification checklist

```sh
curl -s https://road-qi-backend.onrender.com/healthz
curl -s https://road-qi-backend.onrender.com/api/meta
curl -s https://road-qi-backend.onrender.com/api/jobs
curl -s -m 10 -N https://road-qi-backend.onrender.com/api/stream
```

1. Check source kafka, kafka_connected true, has_data true, recent messages and increasing applied counts during a run.
2. Check browser requests target Render, successful CORS for the exact site origin, REST panels and SSE reconnect behavior.
3. Exit built-in demo, select the new run and JOB_9924. Verify recommendation R_B, moving truck marker on DETOUR_1/2/3, movement-confirmed route change and completed delivery.
4. Check unknown/expired road evidence remains visible and labels identify synthetic/proposed results. Separate scenario time from processing wall time.
5. Test Render wakeup/restart and retained-history reconstruction; record the successful run and a backup capture.

## Recovery, deployment choices and remaining gates

Vercel normal request functions have bounded execution and separate process memory, so the current KafkaReader/Store runs on Render. An alternative all-Vercel design could use a Daemon consumer plus a shared persistent projection; that refactor is not implemented. Changing browser polling alone does not persist consumer state.

The optional backend container is api/Dockerfile, built with repository root as context. Its Docker build remains unverified. The root Dockerfile builds Condense workers/source and includes sim; web/mobile/api are separate from that image.

Latest rerouting rollout, hosted browser walkthrough, PWA offline behavior, durable state and sustained load/recovery remain open. Frontend/backend availability is user-reported, and Render Kafka/data connectivity was independently checked. Exact frontend origin inventory and source image SHAs require owner confirmation.

Rollback uses the previous Vercel or Render deployment and the previous Condense image as appropriate. Preserve topic history and compatible references. The old condense-hosting-test branch was an unused frontend-hosting experiment; its existence is historical and no deletion is performed here.

Suggested AI handoff prompt — Read docs/AI_CONTEXT.md, docs/TEAM_HANDOFF.md, docs/SIMULATOR_RUNBOOK.md, docs/FRONTEND.md and this handoff. Help verify the Vercel frontend, Render Kafka backend and Condense fourth-truck diversion against the same run. Preserve secrets, existing deployment declarations and recovery guards. Distinguish implemented, observed and pending work.
