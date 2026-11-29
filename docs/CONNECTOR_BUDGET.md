# Connector and topic budget

Updated 29 November 2026 (IST). Saved rules specify at most ten connectors; the ten-topic ceiling is user-reported. Verify organizer accounting and the complete workspace inventory.

## Intended deployments

| Deployment | Role | Count |
| --- | --- | --- |
| road-qi | normalize | 1 |
| road-qi-matcher | match | 1 |
| road-qi-passes | passes | 1 |
| road-qi-scorer | rqi | 1 |
| road-qi-decisions | decide | 1 |
| road-qi-simulator | simulate | 1 |
| Intended total | Five processors plus one source | 6 |

Broker connectors, older/stopped deployments and other team services may count too. Keep one intended replica per role. The simulator consumes recommendations and publishes source events within the same deployment. The Vercel apps and Render API are external hosts; verify whether organizer rules count other integrations separately.

## Seven active topic names

All names use `batch-ao_-` as prefix.

| Suffix | Purpose | Last known partitions |
| --- | --- | --- |
| positions | Raw source positions | Verify current broker |
| positions-normalized | Validated positions and matcher recovery | 2 |
| positions-matched-scoring | Vehicle road matches and pass recovery | 2 |
| road-evidence-v2 | Passes, synthetic traffic and copied clocks | 1; supported multi-partition layout pins writers to 0 |
| rqi-segments | Road scores for app/backend and decisions | 2 |
| sim-control | Source lifecycle and scenario clock | Verify current broker |
| job-decisions | Route costs, delivery status and alert events; simulator feedback | 1 |

Latest earlier inventory included unused positions-matched-v2 and road-evidence, giving nine physical topics if both remain. Earlier normalized-v2 and positions-matched may have been deleted; their current existence is unverified. Count the actual list before creating anything.

The rerouting demo uses these existing seven names. It adds no route-feedback, jobs, health, frontend or extra clock topic. Consumer group names do not add topics. Retention settings are per topic; normalized's reported one-day override does not establish the settings of another topic. See [TOPICS_AND_FRONTEND.md](TOPICS_AND_FRONTEND.md) and [SIMULATOR_RUNBOOK.md](SIMULATOR_RUNBOOK.md).
