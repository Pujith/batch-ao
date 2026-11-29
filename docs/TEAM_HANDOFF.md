# Team handoff — 29 November 2026 (IST)

**Frontend teammate: start with [TOPICS_AND_FRONTEND.md](TOPICS_AND_FRONTEND.md).** It names every active/unused/historical topic, explains writers/readers, gives exact JSON paths, static map geometry, revision/upsert keys, partition/retention status and backend-consumer guidance. It is the current topic reference; older AI_USAGE entries describe their date.

## Product and current delivery

Road-QI infers suspicious road stretches from repeated localized vehicle slowdowns with traffic context. Current demo uses synthetic highway geometry and explicitly PROPOSED speed-only scoring. It is not physical roughness measurement. Core processing stays in Condense; the planned BFF only projects processed output for the browser.

All four workers are now user-reported running:

| Deployment/role | Input -> output (prepend batch-ao_-) | Behavior |
| --- | --- | --- |
| New normalizer / normalize | positions -> positions-normalized | Validate, preserve source identity/time, add speed_mps/provenance |
| road-qi-matcher / match | positions-normalized -> positions-matched-scoring | Directed road match/unmatched diagnostics |
| road-qi-passes / passes | positions-matched-scoring -> road-evidence-v2 | Vehicle passes, moving/stop statistics and prior journey references |
| road-qi-scorer / rqi | road-evidence-v2 -> rqi-segments | Independent-vehicle and explicit traffic evidence -> proposed RQI |

Names do not select roles: ROAD_QI_STAGE does. Scoring requires ROAD_QI_SCORING_PROFILE=proposed-dev. Current evidence-v2 has one partition; matched/scored topics have two. Older normalizer names included road-qi-v2 and road-qi-2; latest exact display name is not independently inventoried. Guided scoring version is 0.0.7; per-image source SHA is not independently confirmed.

The simulator runs separately in the IDE terminal. Set KAFKA_EVIDENCE_TOPIC=batch-ao_-road-evidence-v2 as well as raw/control bindings; without explicit traffic the corresponding run remains unknown. It publishes closed-world synthetic fleet-count density upper bounds, not real traffic or road-quality labels. Ground truth must never colour the map as an inferred result.

## Verified evidence

- Finite simulator delivered 1108 positions. Uploaded worker logs confirm 1108 new normalized/matched outputs (1100 matched, eight explicit unmatched), no application errors.
- Matcher restart replayed 1110 cumulative records with zero republished output.
- Latest pass logs advanced from 1109 inputs/nine passes to 2217 inputs/18 passes: nine new passes for 1108 additional matched records.
- Scorer first replayed nine earlier evidence records without republishing. Fresh run then consumed 25 new evidence inputs and emitted 51 updates; latest logs classify HW_SLOW poor, HW_RECOVERY good and HW_APPROACH unknown. Multiple score updates are not independent vehicle votes.
- Full latest RQI payload has not yet been fetched. Local sample JSON is labelled example, not live evidence. Broker reset/timeouts were followed by successful output; do not call all future connectivity problems resolved.

## Read next

| File | Purpose |
| --- | --- |
| [FRONTEND_DEPLOYMENT_HANDOFF.md](FRONTEND_DEPLOYMENT_HANDOFF.md) | **Deployer start here:** Vercel projects, BFF hosting, environment, gates, verification checklist |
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

Schemas and complete local examples: schemas/ and fixtures/valid/. Static map reference: config/reference-segments.dev.json. Code: adapters/condense/{app,worker,match_worker,score_worker}.py, core/{matching,scoring,contracts}.py and sim/publish.py. Current local suite: 57 passing tests; runtime/broker cases use doubles except separate user-supplied live evidence.

## Important operations

- Changing a Condense env declaration requires draft -> start IDE -> add/import -> save -> republish before it appears in deployment form. Do not discover missing declarations during deployment. Publisher evidence variable is terminal-only.
- PyPI timeouts were fixed using organizer HTTPS mirror; Dockerfile now includes that mirror separately from IDE pip settings. New IDE containers may lose cached Git authentication; use authorized token privately, not account password or token-bearing URLs.
- Thirty-minute retention expired early history. Current normalized topic was recreated with reported one-day retention. Retention on new scoring topics still needs organizer verification. Preserve history for replay; no offset reset can restore expired records.
- Replay is bounded, offset-zero and at least once, not durable checkpoints/exactly once. New fingerprinted groups can intentionally republish history. Deduplicate/upsert outputs.
- Preview Logs numeric field controls displayed line count (1000 exposed history). Startup/green status alone does not prove processing. Full topic guide records temporary batch-fetch behavior and how to inspect safely.

## Remaining work

Fetch latest RQI payload, build/connect frontend BFF and map using final scores/matched positions, preserve run isolation and expiry. Full confounders, session timeout, wall-clock scoring emission heartbeat, watermarks, late revisions, durable checkpoints/outbox, health, stretches/hazards, route decisions and broad load/crash proofs remain incomplete. Do not promise those on the dashboard.

Suggested AI prompt: "Read docs/TOPICS_AND_FRONTEND.md, docs/TEAM_HANDOFF.md, docs/SCORING_RUNBOOK.md and docs/CONFIGURE26_BUILD_SPEC.md. Build a read-side BFF/dashboard for the current scores and matched positions. Keep all inference in Condense, separate simulation runs, use schema paths and revisions, preserve unknown/stale values, and never expose Kafka secrets in the browser."
