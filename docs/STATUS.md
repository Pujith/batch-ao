# Road QI delivery status

Updated 29 November 2026 (IST). Current implementation baseline is `afd69ae`. Start with [TEAM_HANDOFF.md](TEAM_HANDOFF.md); AI assistants should also read [AI_CONTEXT.md](AI_CONTEXT.md).

## Implementation and verification

| Area | Current evidence | Remaining verification |
| --- | --- | --- |
| Normalize, match, passes, score | Live worker logs and fetched Kafka records confirm processing and basic replay | Long-running recovery, retention and load |
| Delivery decisions | Live `route_costs` and `alert` records supplied by user; Render consumes them | New image rollout for route adoption |
| Hosted simulator | `simulate` role and populated JSON implemented; backend currently receives fresh `road-demo` records | Exact source image/version and restart behavior |
| Fourth-truck diversion | Full offline chain confirms recommendation R_B, detour GPS/matches, route adoption and completed delivery | Publish and deploy latest matching/scoring/decision/source images; capture live proof |
| Render FastAPI | Independently fetched `/healthz` reports Kafka connected; `/api/meta` reports data and fresh messages | Hosted browser/CORS/SSE and restart rehearsal |
| Vercel web/mobile | Hosted frontend user-reported; standalone Vite apps and first-visit tours implemented | Full new rerouting walkthrough in hosted browser; PWA offline behavior |
| Health, maintenance, idle and hazards | UI and built-in demo fixtures exist; Kafka capabilities for health/idle/hazards are false | Real telemetry contracts and Condense processing |

Latest read-only backend observation on 29 November reported run `road-demo-b99f9173c1fd-000002`, message age 0.9 seconds, 2252 matched records, 292 RQI records, 327 route snapshots and 13 alert events applied, with no drops reported. Counts are backend-lifetime totals across retained runs; they do not establish four-truck diversion on the deployed image.

## Verified examples and corrections

- Original three-truck finite source confirmed 1108 positions; logs confirmed 1100 matches and eight unmatched observations.
- Matcher rebuilt 1110 retained inputs without republishing. Pass/scorer logs confirmed pass generation and restart reconstruction.
- User fetched HW_SLOW revision 17 for `scoring-demo-59ae040376b8-000001`, RQI 0 / poor, three independent vehicles and heuristic confidence about 0.163. The zero represents maximum proposed speed penalty.
- First live delivery run published nine route snapshots and three alert events. Its JOB_9921 400-second delay exposed a clock bug. Fix `f0f51d1` uses the truck's position time for arrival and excludes future road scores from earlier ETA evaluations.
- Render's missing `web/dist` root error was corrected in `459a671` with optional static mounting and an API landing response.
- `8eb3346` added the independent simulator role; `cbcf668` added four jobs/trucks; `afd69ae` added decision-driven diversion and detour matching. Commits require explicit Condense image publication and rollout.

## Tests and operating limits

All 134 tests passed locally after fixing late-score route recalculation and simulator diagnostics. The suite covers contracts, core logic, broker doubles, BFF responses and a complete offline feedback-driven rerouting chain. Local Python was 3.14; the root image uses Python 3.12 and Render logs report 3.12.8. Docker build and the latest live rerouting rollout remain unverified.

Matching/pass/scoring recovery requires retained offset-zero history, fixed partition layout and a 100000-record input budget per partition. The BFF keeps projections in one process and rebuilds from retained topics. Durable checkpoints, outbox, full watermarks/late corrections and broad production load/crash proof remain future work. Normalized retention is user-reported as one day; other effective topic settings need a current broker check.

Next action is the [simulator rollout](SIMULATOR_RUNBOOK.md#upgrade-and-new-variables), followed by a hosted live walkthrough and recording. Keep synthetic/proposed labels, unknown detour quality and unsupported signals visible.

The reported source RuntimeError near 1,100 positions prompted a reproduced late-RQI fork-wait regression. Decisions now recalculate on RQI arrival without advancing the vehicle clock; source logs expose authored error labels and wait counters. Deploy updated decisions, then simulator; bindings are unchanged. Exact original live cause and the new hosted outcome remain unverified.
