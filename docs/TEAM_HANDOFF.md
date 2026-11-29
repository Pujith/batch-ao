# Team handoff — 29 November 2026 (IST)

**Deploying the dashboard and mock API: start with [FRONTEND_DEPLOYMENT_HANDOFF.md](FRONTEND_DEPLOYMENT_HANDOFF.md)** (one root-level Vercel project, gates and checklist). The PWA can remain separate; Kafka mode still needs an external always-on reader and durable projection. **Frontend or data work: [TOPICS_AND_FRONTEND.md](TOPICS_AND_FRONTEND.md).** It names every active/unused/historical topic, explains writers/readers, gives exact JSON paths, static map geometry, revision/upsert keys, partition/retention status and backend-consumer guidance. It is the current topic reference; older AI_USAGE entries describe their date.

## Product and current delivery

Road-QI infers suspicious road stretches from repeated localized vehicle slowdowns with traffic context. Current demo uses synthetic highway geometry and explicitly PROPOSED speed-only scoring. It is not physical roughness measurement. Core processing stays in Condense; the BFF in `api/` only projects processed output for the two browser apps (`web/` fleet manager dashboard, `mobile/` driver PWA).

All four workers are now user-reported running:

| Deployment/role | Input -> output (prepend batch-ao_-) | Behavior |
| --- | --- | --- |
| New normalizer / normalize | positions -> positions-normalized | Validate, preserve source identity/time, add speed_mps/provenance |
| road-qi-matcher / match | positions-normalized -> positions-matched-scoring | Directed road match/unmatched diagnostics |
| road-qi-passes / passes | positions-matched-scoring -> road-evidence-v2 | Vehicle passes, moving/stop statistics and prior journey references |
| road-qi-scorer / rqi | road-evidence-v2 -> rqi-segments | Independent-vehicle and explicit traffic evidence -> proposed RQI |

**Planned fifth worker (Phase 2, code and tests done, not deployed):**

| Deployment/role | Input -> output (prepend batch-ao_-) | Behavior |
| --- | --- | --- |
| road-qi-decisions / decide | positions-matched-scoring + rqi-segments -> job-decisions | Ranks candidate routes and judges each delivery window for hardcoded synthetic jobs (`config/jobs.dev.json`); publishes route_costs and SLA alerts. The output topic exists; it needs one Condense Transform and changes nothing in the other workers: [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md) |

Names do not select roles: ROAD_QI_STAGE does. Scoring requires ROAD_QI_SCORING_PROFILE=proposed-dev. Current evidence-v2 has one partition; matched/scored topics have two. Older normalizer names included road-qi-v2 and road-qi-2; latest exact display name is not independently inventoried. Guided scoring version is 0.0.7; per-image source SHA is not independently confirmed.

The simulator runs separately in the IDE terminal. Set KAFKA_EVIDENCE_TOPIC=batch-ao_-road-evidence-v2 as well as raw/control bindings; without explicit traffic the corresponding run remains unknown. It publishes closed-world synthetic fleet-count density upper bounds, not real traffic or road-quality labels. Ground truth must never colour the map as an inferred result.

## Frontend, BFF and phases (state at 29 November 2026)

| Phase | Apps | Data |
| --- | --- | --- |
| 1: road quality, hazards | Built (dashboard map, segment detail; driver bad-road card, road-ahead strip, offline) | **Real**: RQI and matched positions through the BFF. Hazard zones and hazard-ahead alerts need a hazard stage that does not exist |
| 2: routes, deliveries, delivery alerts | Built (Routes, Deliveries, Alerts; driver delivery, route, delay warning) | **Real after the `decide` stage is deployed** and `KAFKA_DECISIONS_TOPIC` is set; mock fixtures otherwise |
| 3: vehicle health, maintenance, idle, truth | Built | Mock fixtures only; no health or idle stage. Truth versus detected and BFF health are real |

The BFF (`api/`) has three sources: mock fixtures (`BFF_SOURCE=mock`, default), live Kafka (`BFF_SOURCE=kafka`) and offline file replay (`BFF_REPLAY_FILE`). Kafka mode reads only processed outputs (RQI, matched positions and, when configured, decisions), never commits offsets and rebuilds in memory on start. Stages without a pipeline report `available: false` and the apps say "stage not deployed". The apps carry no credentials; the Vite dashboard (`web/`) is deployed separately from the public API, while Kafka mode requires an always-on reader and durable projection.

## Verified evidence

- Finite simulator delivered 1108 positions. Uploaded worker logs confirm 1108 new normalized/matched outputs (1100 matched, eight explicit unmatched), no application errors.
- Matcher restart replayed 1110 cumulative records with zero republished output.
- Latest pass logs advanced from 1109 inputs/nine passes to 2217 inputs/18 passes: nine new passes for 1108 additional matched records.
- Scorer first replayed nine earlier evidence records without republishing. Fresh run then consumed 25 new evidence inputs and emitted 51 updates; latest logs classify HW_SLOW poor, HW_RECOVERY good and HW_APPROACH unknown. Multiple score updates are not independent vehicle votes.
- Frontend end to end (observed by the assistant, not user logs): a fresh simulator run (`e2e-phase1`) went through the deployed workers; the BFF in Kafka mode, reading the live topics read-only, applied the new RQI and matched records without drops, and the dashboard showed HW_SLOW poor, HW_RECOVERY good, HW_APPROACH unknown, with the source chip "Synthetic scenario via Kafka".
- Phase 2 stage verified offline only: a full synthetic run through the planner (JOB_9921 late alert then cleared on arrival, JOB_9922 on track, JOB_9923 at risk), worker tests with broker doubles and BFF API tests. Never run against the broker; `job-decisions` exists but was empty at the last read-only check.
- Full latest RQI payload has not yet been fetched. Local sample JSON is labelled example, not live evidence. Broker reset/timeouts were followed by successful output; do not call all future connectivity problems resolved.

## Read next

| File | Purpose |
| --- | --- |
| [FRONTEND_DEPLOYMENT_HANDOFF.md](FRONTEND_DEPLOYMENT_HANDOFF.md) | **Deployer start here:** standalone Vercel dashboard, separate public API, optional mobile deployment, Kafka gates and verification checklist |
| [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md) | Phase 2 route cost and SLA stage: topics, deployment steps, behaviour and limits |
| [FRONTEND.md](FRONTEND.md) | Frontend/BFF package structure, components, API contract, rules |
| [../DESIGN.md](../DESIGN.md) | Locked design system (Furrow, light only) |
| [TOPICS_AND_FRONTEND.md](TOPICS_AND_FRONTEND.md) | Current topic inventory, UI feeds, fields and read-side integration |
| [SCORING_RUNBOOK.md](SCORING_RUNBOOK.md) | Reproduce/deploy passes and scoring; profiles, source traffic, limits |
| [CONDENSE_MAPPING.md](CONDENSE_MAPPING.md) | Current stage/binding/key map |
| [STATUS.md](STATUS.md) | Delivery evidence and open work |
| [STREAMING_RUNBOOK.md](STREAMING_RUNBOOK.md) | Publisher, normalization/matching operation and historical recovery incident |
| [CONTRACTS_AND_MATCHING.md](CONTRACTS_AND_MATCHING.md) | Contract/matching foundation |
| [CONNECTOR_BUDGET.md](CONNECTOR_BUDGET.md) | Actual/conditional topic and component counts |
| [CONFIGURE26_BUILD_SPEC.md](CONFIGURE26_BUILD_SPEC.md) | Accepted scope; planned features are not all implemented |
| [AI_USAGE.md](AI_USAGE.md) | Dated implementation, validation and corrections |

Schemas and complete local examples: schemas/ and fixtures/valid/. Static map reference: config/reference-segments.dev.json. Code: adapters/condense/{app,worker,match_worker,score_worker,decision_worker}.py, core/{matching,scoring,routing,contracts}.py, sim/{publish,jobs}.py, api/{main,kafka_source,ops}.py, web/, mobile/, shared/. Current local suite: 119 passing tests with FastAPI installed (the API tests are skipped without it); runtime/broker cases use doubles except separate user-supplied live evidence.

## Important operations

- Changing a Condense env declaration requires draft -> start IDE -> add/import -> save -> republish before it appears in deployment form. Do not discover missing declarations during deployment. Publisher evidence variable is terminal-only.
- PyPI timeouts were fixed using organizer HTTPS mirror; Dockerfile now includes that mirror separately from IDE pip settings. New IDE containers may lose cached Git authentication; use authorized token privately, not account password or token-bearing URLs.
- Thirty-minute retention expired early history. Current normalized topic was recreated with reported one-day retention. Retention on new scoring topics still needs organizer verification. Preserve history for replay; no offset reset can restore expired records.
- Replay is bounded, offset-zero and at least once, not durable checkpoints/exactly once. New fingerprinted groups can intentionally republish history. Deduplicate/upsert outputs.
- Preview Logs numeric field controls displayed line count (1000 exposed history). Startup/green status alone does not prove processing. Full topic guide records temporary batch-fetch behavior and how to inspect safely.

## Remaining work

Deploy the Phase 2 `decide` stage and the combined dashboard/mock API (see [DECISIONS_RUNBOOK.md](DECISIONS_RUNBOOK.md) and [FRONTEND_DEPLOYMENT_HANDOFF.md](FRONTEND_DEPLOYMENT_HANDOFF.md)); for Kafka mode, choose the external reader host and check broker reachability from it; fetch the latest RQI payload. Still missing in the pipeline: hazard stage, vehicle health join and idle stage (Phase 3 and hazard alerts show "not deployed" or mock data). Full confounders, session timeout, wall-clock scoring emission heartbeat, watermarks, late revisions, durable checkpoints/outbox, health, stretches/hazards, route decisions and broad load/crash proofs remain incomplete. Do not promise those on the dashboard.

Suggested AI prompt (deployment): "Read docs/FRONTEND_DEPLOYMENT_HANDOFF.md, docs/FRONTEND.md, docs/DECISIONS_RUNBOOK.md and docs/TEAM_HANDOFF.md. Help me deploy web/ and the mock API together as one root-level Vercel project; keep mobile/ optional and plan Kafka mode around an external always-on reader and durable projection. Keep inference in Condense, never ask for or accept credentials, and say what is unverified instead of guessing."
