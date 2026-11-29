# AI assistance disclosure

## 29 November 2026 — late-score rerouting recovery

- OpenAI ChatGPT/Codex reproduced a fork-wait timing defect with an offline regression: RQI arriving after the fourth truck stopped was stored without triggering a recommendation. Accepted RQI now triggers route recalculation at the existing vehicle clock. The source honors newer withdrawn advice and logs safe authored runtime labels plus route-wait counters.
- All 134 tests passed locally, including the previously failing delayed-score feedback chain and error-label privacy checks. Update decisions before simulator; no environment changes. Original live generic RuntimeError does not prove the exact cause; hosted rollout remains unverified.

## 29 November 2026 — documentation and AI-context reconciliation

- OpenAI ChatGPT/Codex refreshed README, team handoff, status/open items, Condense mapping/budget, technology baseline, topic/frontend guidance, deployment handoff, decision/scoring/streaming/matching guides and simulator import notes. Added docs/AI_CONTEXT.md as the repository entrypoint for future assistants and updated the workspace living context.
- Reconciled six intended deployments, seven active topic names, live delivery/Render evidence, built-in frontend fixtures versus Kafka mode, and the tested recommendation-driven fourth-truck flow. Recorded the exact source feedback variables and rollout order. Preserved historical observations and the accepted specification while correcting superseded operational claims.
- Validation used relative Markdown-link checks, required-variable/role/topic consistency checks and git diff --check. The application test baseline remains 132 passing tests from afd69ae. No application behavior, broker settings, hosting purchases or deployment actions were changed in this documentation task.

## 29 November 2026 — recommendation-driven fourth-truck diversion

- OpenAI ChatGPT/Codex connected the hosted simulator to processed job recommendations using an independent reader, added detour GPS movement and matching reference geometry, and updated delivery tracking to adopt the alternative confirmed by movement. The fourth truck departs after the first three probes. Updated source declaration JSON and runbooks with rollout order and feedback variables.
- Offline end-to-end checks exercise real normalization, matching, pass aggregation, scoring, route recommendation, source acceptance, detour traversal and delivery completion. All 131 tests passed locally, and git diff --check passed. Docker build and hosted rollout remain unverified. Detour speed is a synthetic assumption and road quality remains unknown until supported.

## 29 November 2026 — four trucks for the hosted demo

- OpenAI ChatGPT/Codex added a hosted four-truck scenario with 60-second departure spacing and a fourth delivery job. The simulate role selects this scenario; the terminal default fixture stays available. Updated source and decision runbooks.
- All 35 simulator/deployment/routing/decision tests passed locally. Regression verifies four distinct vehicles overlap in the run and the decision loader supplies four jobs. Live Condense images still need publication and deployment.

## 29 November 2026 — IDE-independent simulator source

- OpenAI ChatGPT/Codex added a `simulate` role using the existing publisher, included its package/scenario in the Condense image, and guarded interactive password prompts for headless execution. Prepared a populated environment declaration template and deployment runbook. Source settings default to repeated cycles at normal speed.
- All 14 simulator, source-deployment and decision-worker tests passed locally, including dispatch, missing-password handling and description lengths. Docker build and live Condense rollout remain unverified.

## 29 November 2026 — separate Vite and API deployments

- Tool: OpenAI Copilot SDK in VS Code. Removed the combined Vercel web build/bundle settings and configured the Vite app to use the public API origin by default, while keeping local development on its `/api` proxy; updated standalone deployment documentation.
- Verification: `git diff --check` passed. npm is unavailable in this environment, so the web production build was not run; the standalone Vercel deployment has not been verified. The API origin is owner-supplied and may be overridden with `VITE_API_BASE`.

## 29 November 2026 — support backend deployment without web assets

- OpenAI ChatGPT/Codex investigated Render startup logs showing GET/HEAD `/` failed because `web/dist` was missing after a Python-only build. Made static mounting conditional on the build directory, with a JSON API landing response when absent. Added regressions for both hosting modes and documented Render/Vercel settings. All 41 BFF mock/API/Kafka tests passed locally; git diff --check passed. Local tests used Python 3.14; the reported Render runtime is Python 3.12.8.

## 29 November 2026 — correct delivery decision time across input streams

- OpenAI ChatGPT/Codex investigated user-supplied live decision payloads and 1,014 skipped evaluations. Corrected routing to use each vehicle observation's time for ETA and arrival, prevent RQI from advancing vehicle time, and exclude future road scores from earlier evaluations.
- Added regressions for RQI arriving first and a different vehicle arriving ahead. All 27 routing and decision-worker tests passed in the local Python environment. Condense rollout and a fresh live run remain owner steps.

## 29 November 2026 — delivery time-window pipeline walkthrough

- Tool used was OpenAI ChatGPT/Codex. Reviewed the decisions worker, routing engine, job fixtures, frontend contracts and deployment handoff. Expanded DECISIONS_RUNBOOK with the delivery pipeline, exact SLA thresholds, job windows, API mapping and demo sequence. Added links from both frontend documents.
- Phase 2 and Phase 3 deployment is a user-requested walkthrough assumption. Verified the documented paths and rules against local implementation. Application code and live deployment were not changed.

## 29 November 2026 — Phase 2 route cost and delivery SLA stage

- Tool: Anthropic Claude (Claude Code). Produced `core/routing.py` (pure route cost and SLA engine), the `decide` Condense worker, three contracts (`delivery_job`, `route_costs`, `alert`) with fixtures, routing parameters and a route-only network config (all PROPOSED), hardcoded synthetic jobs (`config/jobs.dev.json`, installed per run when a vehicle's first matched position arrives; an earlier simulator job-topic design was removed on the user's decision), BFF support for decisions, UI handling of finished and route-only items, a deployment variable template and DECISIONS_RUNBOOK.
- Verification: unit and end-to-end tests with real offline pipeline output (replay determinism, late then arrival lifecycle, observed-speed detour choice, off-route, stopped vehicle, expired evidence, rebuild publishes nothing), worker tests with broker doubles, BFF and HTTP API tests. A read-only metadata check on the shared broker confirmed `job-decisions` exists and is empty. The stage has **not** been deployed or run against the broker; no processing was run outside Condense.

## 29 November 2026 — Vercel mock API deployment preparation

- Tool: OpenAI Copilot SDK in VS Code. Added Vercel's FastAPI entrypoint and explicit function bundle files. Deployment logs showed Vercel installs required Python packages from `pyproject.toml`, so FastAPI/Uvicorn are declared as project dependencies rather than optional extras or root `requirements.txt` entries. Updated the deployment handoff for mock mode. Kafka mode remains deferred until an always-on reader and durable read model are available.
- Verification: JSON and whitespace checks passed. Python and npm are unavailable in the current environment; no local test suite or Vercel deployment was run.

## 29 November 2026 — hard-coded production frontend/API origins

- Tool: OpenAI Copilot SDK in VS Code. Added production defaults for the deployed API base and web CORS origin so the web/API deployment works without Vercel environment variables. Updated the frontend default to the latest API deployment URL, `https://batch-ao-oyfckyfvo-at-1253.vercel.app`. Existing environment variables remain optional overrides for other domains.
- Verification: The live API returned 200 for `/healthz`, `/api/meta`, and `/api/segments`; CORS headers and the `/api/stream` event snapshots were verified with the production web origin. `git diff --check` passed.

## 29 November 2026 — combine web dashboard and mock API

- Tool: OpenAI Copilot SDK in VS Code. Configured the Vercel FastAPI project to build the Vite dashboard and serve its static assets with the API on the same origin. The web client defaults to relative `/api` URLs; the PWA can remain separate.
- Verification: Reviewed Vercel's current FastAPI static-asset and build-script documentation. Local Vercel build could not be run because Node/npm are unavailable; verify the combined project on Vercel before relying on it.

## 29 November 2026 — web dashboard, driver PWA, BFF and deployment handoff

- Tool: Anthropic Claude (Claude Code) with the third-party Hallmark design skill (nutlope/hallmark, MIT, installed project-level; Together AI features unused). Produced `web/`, `mobile/`, `shared/`, `api/` (mock, Kafka and file-replay BFF), `DESIGN.md`, `tests/test_bff_kafka.py`, FRONTEND.md and the Vercel deployment handoff. React, Vite, TypeScript, FastAPI, uvicorn and Red Hat fonts are third-party (open-source licences).
- Phases 2 and 3 added later the same day: route comparison, deliveries, unified alerts, vehicle health, idle and pipeline/truth views in both apps, backed by clearly labelled mock logic in `api/ops.py` (no pipeline stage exists for them) and "not deployed" answers in Kafka mode. A fresh simulator run was published to the shared broker at the user's request to verify Phase 1 end to end.
- Verification: Python tests pass (13 for the Kafka source with broker doubles, plus API end-to-end tests that need FastAPI); both apps pass `tsc -b` and `vite build`; static Hallmark lint clean; browser checks against the mock BFF, a file replay of real pipeline output and the live Kafka topics through the BFF (read-only). One bug found and fixed in review: a silent stalled stream stayed "Live". Not verified: hosted deployment, BFF container image, PWA offline mode, render lint.
- The Kafka credentials were loaded from the local ignored environment file by the user's instruction for read-only checks and never printed or committed.

## 29 November 2026 — current topic inventory and frontend integration handoff

- User requested purpose/usage of every topic and frontend data-source guidance. Added TOPICS_AND_FRONTEND with six active streams, two unused recent topics, two older historical names with uncertain existence, writers/readers/keys, exact JSON paths, revision/run projection rules, geometry coordinates, backend-only Kafka access and dedicated groups. Recorded current evidence-v2 one-partition input and scorer display name; old bindings are labelled historical.
- Updated mapping, scoring/streaming runbooks, README, team handoff, status, open items and budget to avoid stale v2/old-evidence instructions. Live pass/scoring/replay evidence now distinguished from local example payloads and remaining unverified numeric RQI/frontend delivery. No invented HTTP endpoints or frontend implementation claim.
- Validation: checked local Markdown links and topic strings/JSON field paths against current schemas/fixtures. Documentation-only change; no application tests or broker/deployment changes. Retention is reported per topic without assuming organizer changes propagated.


## 29 November 2026 — support default two-partition evidence topics

- User reports road-evidence defaults to two partitions and organizers may not permit one. Removed prototype single-partition-topic guard. Pass worker outputs and optional simulator traffic/control evidence copies explicitly target partition 0. RQI consumes that ordered stream and fails closed for nonempty history/committed offsets or delivered records on any other evidence partition. No topic deletion or offset reset needed for an unused second partition.
- Added focused checks for all writers' explicit routing, two-partition assignment and rejection of nonzero-partition evidence without commit. Existing partition layout/history guards and replay contract retained; fingerprint includes routing version. Updated scoring/budget/status/handoff docs. No live deployment or broker mutation performed; updated passes/rqi image and publisher install are required.


## 29 November 2026 — Docker build uses organizer package mirror

- User build logs show repeated pypi.org timeouts before a misleading no-matching-distribution summary for the unchanged confluent-kafka pin. Updated Dockerfile install to use organizer-provided HTTPS Tsinghua mirror, configurable through ROAD_QI_PIP_INDEX_URL, timeout 60/retries 3. Dependency pins and TLS verification unchanged. IDE pip settings alone do not affect Docker build steps.
- Checked Dockerfile diff and confirmed pinned Kafka version in the existing local environment. Local Docker daemon remains unavailable; successful Condense rebuild is still to verify. Updated scoring runbook; no worker runtime/configuration changes performed.


## 29 November 2026 — explicit topic-cap audit

- User flags possible maximum ten topics. Added explicit six-active-topic scoring inventory; if all six prior screenshot topics remain, three new topics yield nine physical team topics. No separate traffic/pass/state topics are required. Consumer groups do not add topics. Topic cap remains user-reported, separate from saved ten-connector rule. Updated scoring/budget guides; no code, broker or deployment changes and no tests needed for this documentation-only clarification.


## 29 November 2026 — pass and RQI demo increment

- User authorized implementation, focused checking and commit/push under the deadline. Added strict pass/RQI schemas, samples, proposed/null parameter profiles, pure candidate-excluding pass builder and cross-vehicle speed-only scorer, replay adapters and new image roles. Simulator optionally emits explicit closed-world traffic upper bounds and copies controls to a single evidence log; no quality truth enters inference. Templates now satisfy the under-45-character description limit.
- Local S1 check: nine passes, three independent slow-segment votes with ratios near 0.28, proposed poor RQI; no prior baseline -> unknown approach, absent/dense traffic -> unknown. Focused checks cover late traffic, duplicate/support counts, expiry, replay suppression and failed output/no commit. Full existing suite rerun once; missing new sample fixtures found and supplied before final check. No image build, broker change or live scoring claim.
- Limits documented explicitly: one evidence partition, complete offset-zero history, 100,000-record input cap, no durable checkpoints/outbox, no wall-clock timeout/emission heartbeat/full watermark or late matched revisions, incomplete confounders/health/route/hazard/UI stages. This is a proposed synthetic demonstration, not calibrated road roughness. SCORING_RUNBOOK provides exact operator sequence and frontend fields. Existing core spec preserved.


## 29 November 2026 — live matching verification and team handoff

- Tool: OpenAI ChatGPT/Codex. Updated TEAM_HANDOFF, README, STATUS, STREAMING_RUNBOOK, CONDENSE_MAPPING, OPEN_ITEMS and environment import guide for teammate/AI onboarding and current live evidence. No application behavior changed; simulator/restart work deferred by owner.
- User logs and broker screenshot/full JSON confirm ui-test-005 -> stored matched_position on matched-v2 partition 0 offset 0, preserving provenance, 72 km/h -> 20 m/s and HW_APPROACH east synthetic match. Missing GPS/altitude evidence remains explicit; quality 0.5 is heuristic. Exact live SHA/full environment and saved retention settings were not independently inspected.
- Recorded two-partition fix 1f7ba9c already pushed, wrong-role heartbeat diagnosis, missing-history guard and reported 30-minute retention, advised fresh topic/binding recovery, seven-day development recommendation and persistent checkpoint limitation. Original topics/offsets were not deleted/reset by the assistant.
- Corrected assistant-authored raw UI sample missing required ingested_at/processed_at. Corrected sample succeeded live. Earlier assumption equal displayed first/last offsets meant empty was too strong: matched UI showed 0/0 and Size=1, then fetched the record. Temporary zero-fetch/live-viewer cause remains unknown; no portal bug is established.
- Documentation verification: parsed embedded smoke-test JSON and checked required keys against current schemas, checked local Markdown links and whitespace/diff. No new application tests or broker changes for this docs-only update. Prior implementation validation remains 47 local tests with broker doubles, not live continuous/restart proof. No credentials recorded.

## 29 November 2026 — two-partition deployment compatibility fix

- User reported two partitions on normalized and matched topics; screenshot shows matcher version 0.0.4 Error and a protocol string mistakenly placed in optional CA path. The single-partition guard was a prototype limit introduced by the prior increment.
- Updated assignment/reconstruction to independent matcher, dedupe, committed-offset and replay cursors per partition. Fingerprint now binds fixed topic partition counts and CRC32 routing. All producers explicitly use consistent CRC32; mispartitioned asset records and layout changes fail closed. Publisher accepts multiple partitions. Non-TLS protocols ignore optional CA file values; instructed user to clear the mistaken field.
- Validation: 47 local tests, including two-partition four-vehicle replay equivalence, distinct committed offsets, out-of-order cross-partition arrival, multi-partition assignment callbacks, wrong routing rejection, layout changes and CA/protocol separation. Existing delivery/commit crash and schema tests retained. No broker/image/deployment actions performed; reported coordinator SASL/transport error is not asserted resolved.
- Revised runbook/mapping/budget/status/template to preserve existing two-partition topics and document 100,000-record bound per partition. No topic deletion/migration/offset reset or credential changes required by this fix. Follow-up push is within the user-authorized streaming/matching integration work.

## 29 November 2026 — continuous publisher and Kafka matching integration

- Tool: OpenAI ChatGPT/Codex. Added continuous/finite paced Kafka publisher with retries, unique run namespaces, clock controls and password prompt; shared broker/resource validation; match-role container routing and truth-free packaged reference geometry; retained-input single-partition reconstruction, stable-ID at-least-once matching outputs and role-specific env declarations. Added idle heartbeats, symbolic poll errors and synchronous commit-result checking. Updated runbook/status/deployment instructions.
- Local validation: 42 tests on Python 3.14 using installed confluent-kafka 2.16.0 types and broker doubles. Includes 1,108-record stream/restart equivalence (1,100 matched/eight unmatched), replay without duplicate committed-prefix output, delivery and commit failure recovery, input dedupe/late/drop policies, history/offset/budget guards, assignment callback wiring, pacing, clock validation, retry byte identity and stop behavior. Existing schema/core tests retained. Wheel built/installed outside checkout; publisher imports and packaged schemas/scenario/matching references resolve.
- Limits: no access to Docker daemon socket, no new image build or live Kafka/deployment/rebalance proof. Existing normalization live proof is user-supplied output/log evidence, not a test of this new integration. Full watermarks/control finalization barriers, late revisions, production durable checkpoints/outbox, multi-partition matching and RQI remain unimplemented. Reconstruction assumes preserved uncompacted input from offset zero and stops after 100,000 records; no exactly-once claim.
- User explicitly authorized implementing this increment and pushing it. No credentials collected/committed, no live broker topics/configuration changed and no external services deployed in this turn.

## 29 November 2026 — formal contracts and directed matching

- Tool: OpenAI ChatGPT/Codex. Added six Draft 2020-12 schemas, valid/invalid fixtures, connected skip fixture, semantic/clock validators, local directed matcher and offline matching CLI. Normalizer validates output/provenance; simulator reference export now uses complete envelopes. Updated Docker context, package data and pinned jsonschema 4.25.1 / pyproj 3.7.2; Pydantic models remain future work rather than a second competing contract definition.
- Verification: 27 unittest cases passed on local Python 3.14, including full synthetic highway matching, closest-leg tangents/hairpins, 359/1 headings, wrong direction, ambiguous roads, missing/failed GPS evidence, stop continuity, boundary jitter, skipped segments, impossible/backward/disconnected transitions, duplicate/out-of-order rejection, run reset, clock/schema validation and previous worker/simulator checks. CLI generated/normalized/matched 1,108 positions: 1,100 matched, eight unmatched diagnostics (six switch-pending, two ambiguous). These are fixture results, not measured real-road accuracy.
- Built and installed a wheel outside the source checkout; all six packaged schemas and default simulator scenario resolve. Whitespace checks passed. No Docker build, Python 3.12 dependency compatibility test, broker interaction, deployed matching or durable state/replay proof performed. Algorithm uses in-memory ordered session state; deployment adapter/late corrections remain open.
- All matching parameters are explicitly PROPOSED dev values. No secrets or truth entered inference contracts. Normalization remains the Docker entrypoint; a new Condense build/publication is required to include validation/dependency changes.

## 29 November 2026 — deployment configuration and documentation audit

- Tool: OpenAI ChatGPT/Codex. Created ten-field environment declaration JSON and guide using Condense’s downloaded sample structure; committed/pushed as 9d45557. Defaults remain empty and the password field uses Password type. Live import has not been verified.
- Audited repository docs against source, git history and user-supplied screenshots; updated README, OPEN_ITEMS, TECH_STACK and added STATUS to distinguish successful build/publication from the deployed Error and unverified Kafka connectivity.
- User reports a friend is setting up Kafka. Pure contracts/fixture/algorithm work can proceed independently, while durable recovery and live stream proof remain integration gates. No additional application behavior implemented or tests rerun for these documentation changes.

## 28 November 2026 — normalization deployment preparation

- Tool: OpenAI ChatGPT/Codex. Produced Kafka normalization worker, explicit environment validation, Python 3.12 Dockerfile, pinned worker dependency, restricted Docker context and five additional tests/documentation.
- Nine local unittest cases passed. New tests use mocks for Kafka: successful delivery before commit, no commit on unconfirmed delivery, invalid-record policy, identity/time preservation and prefix/config validation. This does not establish actual broker behavior.
- User confirmed Python 3.12.14 and the original four tests/dry-run simulator inside Condense development environment. Docker image build, dependency install and live Kafka ingress/egress remain unverified. Dependency release existence checked against https://pypi.org/project/confluent-kafka/2.16.0/ .

## 28 November 2026 — initial implementation

- Tool: OpenAI ChatGPT/Codex.
- Produced: technology recommendation, reviewed/revised build-spec portions at the team's direction, initial Python project files, synthetic S1 scenario, offline generator, position checks, tests and setup/integration documentation.
- Validation: four standard-library unittest cases run locally covering reproducibility and cross-run identity, global ordering, cruise/slowdown/recovery and distance-time consistency, separation of ground truth, and rejection of invalid input. CLI dry-run export checked separately.
- Limits: no deployed Condense test, Kafka publish, dependency compatibility/lockfile verification, real-road accuracy experiment, API or UI test yet. Synthetic results do not establish physical road-condition accuracy.
