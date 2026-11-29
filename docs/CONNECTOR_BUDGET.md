# Physical deployment budget — 29 November 2026

The event limit is ten deployed connectors/components per workspace; confirm how custom transforms and broker connections count with the organizers. This document is a plan plus reported evidence, not a verified full workspace inventory.

| Component | Status/evidence | Budget treatment |
| --- | --- | --- |
| road-qi / earlier road-qi-v2 normalization Transform | User supplied live normalized output; latest exact display name/version unverified | 1 known active processing deployment |
| Older road-qi deployment(s) | Earlier 0.0.1 showed Error; current presence/activity unknown | Count any that still count toward platform limit; inspect before adding |
| road-qi-matcher Transform | User logs and fetched matched-v2 record confirm live matching | 1 reported live processing deployment |
| road-qi-passes Transform | Implemented; live deployment pending | +1 planned processing deployment |
| road-qi-rqi Transform | Implemented; live deployment pending | +1 planned processing deployment |
| Simulator publisher | Runs as a process in development terminal, not a new deployed connector in this plan | 0 proposed deployed components; verify platform interpretation |
| Broker connection | User reported configured development broker | Whether this connection counts is unverified |
| Other team/workspace components | No complete inventory supplied | Must inventory; do not assume zero |

The accepted spec proposed one combined normalize/match deployment. This incremental adapter keeps the known working normalizer separate and consumes one reserve slot for matching. That is an explicit physical-plan split, not an additional logical feature or permission to exceed the limit. Remaining pass/evidence/health/decision/output deployments are not created here; reserve/final totals must be recalculated before adding them.

Deployment gate: list all counted components, fill the unknowns above, include the reported live matcher, and require total <=10. If this does not fit, consolidate normalize/match after testing their combined recovery contract; do not exceed the limit or remove other team members’ components without coordination.

This slice has four active logical topics (raw, normalized, matched, control). Retained original topics plus fresh recovery topics can increase physical topic/partition counts; inventory them without deleting data. User confirms normalized and matched topics have two partitions each; raw/control counts must be verified separately. The implementation supports fixed multiple-partition layouts. Static reference geometry is packaged; there are no application-created state/repartition/DLQ topics in this increment. Kafka internal consumer-offset storage is broker-managed. Topic/partition/ACL limits are separate from deployment count. See STREAMING_RUNBOOK.md for names and CONDENSE_MAPPING.md for ownership.

## Scoring topic budget (maximum ten assumed)

The user reports a possible ten-topic cap; treat ten as the planning ceiling until organizers confirm. This is separate from the confirmed ten-connector rule. No automatic application-created topics are hidden in this count; consumer groups are not additional topics. Kafka internal resources are broker-owned; confirm organizer quota accounting rather than adding/deleting internal topics.

| Active logical topic | Purpose |
| --- | --- |
| batch-ao_-positions | Raw positions |
| batch-ao_-positions-normalized | Current 24-hour normalized history |
| batch-ao_-positions-matched-scoring | Fresh retained matched history; reuse matched-v2 instead only if full history/retention is verified |
| batch-ao_-sim-control | Source lifecycle |
| batch-ao_-road-evidence | Passes, explicit traffic and copies of controls in ONE topic, explicitly pinned to partition 0 (two physical partitions supported) |
| batch-ao_-rqi-segments | Scored segment updates |

**Six active topics total.** Reference geometry/config stay in the image, not Kafka. No separate traffic, pass, checkpoint or DLQ topics are added. Reusing matched-v2 replaces matched-scoring; it does not add a seventh active stream.

If all six topics from the user's earlier screenshot still exist (raw, original/v2 normalized, original/v2 matched, control), provisioning matched-scoring/evidence/RQI adds three: **nine physical team topics total, one slot spare**. This is conditional arithmetic, not a current inventory; any additional topic created by teammates consumes that spare slot. The three historical topics then are normalized-v2, matched and matched-v2. Check actual worker bindings and organizer-retention changes before deleting any of them. User permits discarding test data, but do not delete the current 24-hour normalized input. No deletions have been performed by the assistant.

The four processing workers are normalizer, matcher, passes and RQI. Other team deployments and broker-connector accounting still count separately toward the ten-component workspace budget. Do not exceed either limit.

Evidence routing update: the evidence topic may retain the platform default of two partitions. All pass/traffic/clock evidence is pinned to partition 0; unused partitions are checked and must stay empty. This changes no topic/deployment counts.
