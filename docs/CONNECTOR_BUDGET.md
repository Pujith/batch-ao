# Physical deployment budget — 29 November 2026

The event limit is ten deployed connectors/components per workspace; confirm how custom transforms and broker connections count with the organizers. This document is a plan plus reported evidence, not a verified full workspace inventory.

| Component | Status/evidence | Budget treatment |
| --- | --- | --- |
| road-qi / earlier road-qi-v2 normalization Transform | User supplied live normalized output; latest exact display name/version unverified | 1 known active processing deployment |
| Older road-qi deployment(s) | Earlier 0.0.1 showed Error; current presence/activity unknown | Count any that still count toward platform limit; inspect before adding |
| road-qi-matcher Transform | User logs and fetched matched-v2 record confirm live matching | 1 reported live processing deployment |
| Simulator publisher | Runs as a process in development terminal, not a new deployed connector in this plan | 0 proposed deployed components; verify platform interpretation |
| Broker connection | User reported configured development broker | Whether this connection counts is unverified |
| Other team/workspace components | No complete inventory supplied | Must inventory; do not assume zero |

The accepted spec proposed one combined normalize/match deployment. This incremental adapter keeps the known working normalizer separate and consumes one reserve slot for matching. That is an explicit physical-plan split, not an additional logical feature or permission to exceed the limit. Remaining pass/evidence/health/decision/output deployments are not created here; reserve/final totals must be recalculated before adding them.

Deployment gate: list all counted components, fill the unknowns above, include the reported live matcher, and require total <=10. If this does not fit, consolidate normalize/match after testing their combined recovery contract; do not exceed the limit or remove other team members’ components without coordination.

This slice has four active logical topics (raw, normalized, matched, control). Retained original topics plus fresh recovery topics can increase physical topic/partition counts; inventory them without deleting data. User confirms normalized and matched topics have two partitions each; raw/control counts must be verified separately. The implementation supports fixed multiple-partition layouts. Static reference geometry is packaged; there are no application-created state/repartition/DLQ topics in this increment. Kafka internal consumer-offset storage is broker-managed. Topic/partition/ACL limits are separate from deployment count. See STREAMING_RUNBOOK.md for names and CONDENSE_MAPPING.md for ownership.
