# Road QI AI context

Updated 29 November 2026 (IST). Read this before making changes, then consult [TEAM_HANDOFF.md](TEAM_HANDOFF.md) and [STATUS.md](STATUS.md). Current implementation baseline is `afd69ae`; commits and tests do not establish deployed image versions.

## Product and truthfulness

Road QI serves fleet operators and individual vehicle owners. It derives proposed road-quality indications from repeated localized slowdown and traffic context, then compares candidate routes and delivery deadlines. Current geometry, vehicle observations and job windows are synthetic. RQI zero is maximum proposed speed penalty, and heuristic confidence is not a probability. Detour quality remains unknown without sufficient independent support. Financial and health benefits need field validation.

## Implemented system

Five Condense roles normalize/match/passes/rqi/decide process the Kafka flow. A sixth role simulate runs the continuous source independently of the IDE. All topic names use prefix batch-ao_- and are listed exactly in [TOPICS_AND_FRONTEND.md](TOPICS_AND_FRONTEND.md). The seven active suffixes are positions, positions-normalized, positions-matched-scoring, road-evidence-v2, rqi-segments, sim-control and job-decisions.

The hosted four-truck scenario sends three probes first and delays TRUCK_004 until their evidence can reach scoring. sim/reroute.py reads same-run fresh JOB_9924 advice for R_B and emits GPS through DETOUR_1/2/3 and HW_RECOVERY. No recommendation means a timeout rather than a fabricated diversion. Delivery tracking adopts R_B when the matched vehicle enters its unique segment. The matcher/scorers use reference-segments.rerouting.dev.json; map geometry remains base references plus route-network.dev.json. Decisions load jobs.four-trucks.dev.json.

## Deployment and frontend

Publish the next unused Condense version after importing all role declarations. For the rerouting upgrade, update matcher, passes, scorer and decisions first, verify startup/replay, then simulator last. Source adds KAFKA_DECISIONS_TOPIC, its own KAFKA_CONSUMER_GROUP and optional ROAD_QI_SIM_SPEEDUP; default 1, accelerated rehearsal 10. Preserve existing worker declarations in shared drafts. No new topic is needed.

The frontend is hosted on Vercel; the Kafka/FastAPI backend is https://road-qi-backend.onrender.com on Render. Latest read-only check reported status ok, source kafka, has_data true, Kafka connected and fresh messages. Backend state is in memory with replay on restart. Vercel's ordinary request functions do not own the continuous Kafka consumer. Render Free can sleep.

Frontend default API origin is in shared/src/api.ts and VITE_API_BASE overrides it at build time. BFF_CORS_ORIGINS must match the actual web/mobile origins. Use Exit demo/live mode to observe the Condense rerouting feed; ?demo=1 asks for built-in fixtures. Live health/idle/hazard capabilities are false; Phase 3 UI exists but its telemetry inference does not. Never present fixtures as live processing.

## Verification and unresolved work

134 tests passed locally after the late-score rerouting fix. The full offline source-to-decisions feedback test confirms all detour matches, avoidance of HW_SLOW by truck 4, adoption of R_B and completion. Docker build and latest hosted diversion still need verification. Earlier live evidence includes 1108 input positions, matcher replay of 1110 records, supported poor/good/unknown road scores, delivery route/alert events and Render ingestion.

A delivery timing defect was fixed in f0f51d1; older JOB_9921 400-second delay is unverified. Each vehicle's position time now drives its arrival/ETA and future road scores are excluded from earlier calculations. Keep the synthetic scenario clock distinct from processing wall time.

Preserve history and fixed layouts. Matching/pass/scoring reconstruction starts at offset zero and is bounded at 100000 records per input partition. Do not reset offsets to bypass missing history. Evidence writers pin to partition 0. Verify all effective retention and organizer quotas; six intended deployments and seven logical topics exclude unrelated/old workspace components. Do not delete data or deployments without owner authorization.

Keep source changes scoped, preserve unrelated local modifications, record AI assistance in AI_USAGE.md and update this context/status after substantive changes. Never store or request passwords/tokens in documentation. Accepted build specification and historical evidence remain references for intended scope and past observations.

A reproduced fork-wait deadlock is fixed: accepted RQI updates trigger route recalculation at the existing vehicle clock. Update decisions first, simulator second; environment values are unchanged. Source logs now expose safe sim_* RuntimeError labels and route-wait diagnostics. Original live generic error remains insufficient to prove its exact cause.
