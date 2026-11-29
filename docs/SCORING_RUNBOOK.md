# Pass aggregation and RQI demo — 29 November 2026

Current operation is documented in [TEAM_HANDOFF.md](TEAM_HANDOFF.md), [STATUS.md](STATUS.md) and [SIMULATOR_RUNBOOK.md](SIMULATOR_RUNBOOK.md). The hosted source now supports four-truck recommendation feedback, matcher/scorers load the extended detour reference, delivery decisions have live evidence, and the backend runs on Render. The earlier deployment increments and recovery incidents below remain dated operational history. For the new rollout update matcher, passes, scorer and decisions before starting the source.

For an IDE-independent continuous source, deploy the simulator role using [SIMULATOR_RUNBOOK.md](SIMULATOR_RUNBOOK.md).

**Current live bindings and frontend fields:** [TOPICS_AND_FRONTEND.md](TOPICS_AND_FRONTEND.md). The four original scoring-chain workers and later decisions worker have live evidence; supplied logs show HW_SLOW poor, HW_RECOVERY good and approach unknown. Current evidence topic is `batch-ao_-road-evidence-v2` with one partition. The setup instructions below are for reproduction; do not create additional topics if these already exist.

## What this adds

Two new runtime roles in the same image: `passes` reads asset-keyed matched positions and emits directed pass observations; `rqi` reads one ordered evidence stream pinned to partition 0 containing those observations, explicit synthetic traffic and simulation clocks. RQI outputs are keyed by segment. Core inference stays inside Condense. This section describes the original scoring addition. The later rerouting release extends matching references and source feedback; see SIMULATOR_RUNBOOK.

Production parameter values in `config/scoring.json` are null. Both workers require `ROAD_QI_SCORING_PROFILE=proposed-dev`; every usable value is in `config/scoring.dev.json`, version PROPOSED-scoring-dev-v1. These are development proposals, not ratified physical road thresholds.

Observed local synthetic check: 1,108 positions -> nine pass observations (three per road segment). HW_SLOW has three independent vehicles, observed approach references near 90 km/h, moving speeds near 25 km/h, ratios near 0.28 and high observed coverage. With explicit low-density synthetic traffic, the proposed speed-only RQI is 0 / poor. HW_APPROACH stays unknown: no preceding journey reference. No missing traffic, reference or health value is filled with a healthy zero.

## Topic budget

Six active topics total: raw positions, normalized positions, matched-scoring, sim-control, road-evidence-v2 and rqi-segments. Evidence combines pass/traffic/control types in one topic. Old matched-v2 and road-evidence are unused. Latest screenshot plus evidence-v2 creation implies eight physical topics if no further changes occurred; older historical topics may also exist. Count actual team topics before provisioning anything else; the frontend requires no additional topics. See [CONNECTOR_BUDGET.md](CONNECTOR_BUDGET.md); the saved rules confirm ten connectors, while the topic ceiling is user-reported and awaits organizer confirmation.

## Deploy in this order

Publish the updated shared image as the next unused version. The repository Dockerfile now installs pinned requirements using the organizer-provided HTTPS mirror by default, with a 60-second timeout. This is separate from configuring pip in the IDE terminal. Optional build argument ROAD_QI_PIP_INDEX_URL overrides the index for another build environment; TLS verification remains enabled and dependency pins are unchanged. Pull the Dockerfile fix before retrying a PyPI-timeout build. No normalizer rebuild/redeployment is necessary for scoring. For the original scoring-only addition the matcher can retain its image. The current rerouting rollout requires the extended matching/scoring references and updated images.

1. Verify topic budget/permissions and retention **before** starting. These workers reconstruct from offset zero, just like matching. Existing matched-v2 may already have expired early records. Reusing it is allowed only if every partition's first available offset is zero; otherwise provision a fresh retained matched topic. Never bypass the history guard/reset group offsets to hide missing data.
2. For an unambiguous fresh scoring setup, provision:

| Topic | Partitions | Retention |
| --- | --- | --- |
| `batch-ao_-positions-matched-scoring` | 2 | Request/verify 24 hours |
| `batch-ao_-road-evidence-v2` | 1 currently; newer code also supports 2 | Request/verify 24 hours |
| `batch-ao_-rqi-segments` | 2 | Suitable demo retention; request 24 hours for inspection |

Only the organizers can change retention in the observed workspace. Their earlier change to normalized does not establish retention for these topics. Keep existing normalized input and its 24-hour setting. Do not delete existing topics to install this increment. The current bindings below use matched-scoring; matched-v2 is historical and unused. Inventory old topics too.

3. Change existing matcher's KAFKA_OUTPUT_TOPIC to `batch-ao_-positions-matched-scoring` and restart. Keep its input `batch-ao_-positions-normalized`. Output-topic change creates a new fingerprinted matching group, which replays the retained normalized stream and publishes matches into the fresh topic. This is intentional reprocessing; scoring dedupes stable source identities.
4. Deploy two additional Transforms from the newly published image, one replica each. Both fields ROAD_QI_STAGE and ROAD_QI_SCORING_PROFILE must be declared before publication. Condense requires draft -> start IDE -> edit/import declarations -> save -> publish a new version before a new field appears. Guided version is 0.0.7. Existing normalizer/matcher can retain their versions:


| Variable | road-qi-passes | road-qi-scorer |
| --- | --- | --- |
| ROAD_QI_STAGE | `passes` | `rqi` |
| ROAD_QI_SCORING_PROFILE | `proposed-dev` | `proposed-dev` |
| KAFKA_INPUT_TOPIC | `batch-ao_-positions-matched-scoring` | `batch-ao_-road-evidence-v2` |
| KAFKA_OUTPUT_TOPIC | `batch-ao_-road-evidence-v2` | `batch-ao_-rqi-segments` |
| KAFKA_CONSUMER_GROUP | `batch-ao_-passes-v1` | `batch-ao_-rqi-v1` |

Use `deploy/condense/road-qi-passes-variables.json` and `road-qi-rqi-variables.json` as declaration templates (the latter is for the deployment named road-qi-scorer); defaults for assigned connection/topic/group values remain blank. Fill the table values and existing private Kafka authentication. Preserve secrets/title when importing. All descriptions are under 45 characters. Worker groups gain an automatic config/geometry/layout fingerprint. Four processing deployments total (normalizer, matcher, passes, RQI), subject to full workspace limit <=10.

5. In the browser IDE terminal, enter the checkout containing pyproject.toml and pull/install the new code. Existing publisher/worker env values are not assumed inherited by this shell. Use the connection exports in STREAMING_RUNBOOK.md, with raw input `batch-ao_-positions` and control `batch-ao_-sim-control`:

```sh
git pull --ff-only
/tmp/road-qi-publisher/bin/python -m pip install '.[kafka]' \
  --index-url https://pypi.tuna.tsinghua.edu.cn/simple --timeout 60
export KAFKA_EVIDENCE_TOPIC='batch-ao_-road-evidence-v2'
/tmp/road-qi-publisher/bin/python -m sim.publish \
  --cycles 1 --speedup 10 --run-label scoring-demo
```

The mirror is the organizers' supplied workaround for PyPI timeouts. If the temporary environment was lost, first recreate it with `python3 -m venv /tmp/road-qi-publisher`. The publisher prompts privately for a missing SASL password. Never paste it into chat or source files.

The new optional evidence export sends three truth-free segment-traffic records and copies simulation controls into evidence. Traffic uses **total configured scenario fleet count divided by segment length as a conservative occupancy upper bound**, explicitly labelled synthetic closed-world data. It is not real traffic observation and cannot be used with unmodelled outside vehicles. No road-quality labels/ground truth are published. Without KAFKA_EVIDENCE_TOPIC, legacy publisher behavior remains unchanged, but RQI remains unknown unless explicit traffic is supplied separately. Replay of previous matches alone has no new traffic context; run the new publisher with fresh IDs.

6. Look for `passes_output_confirmed` and `rqi_output_confirmed segment=HW_SLOW class=poor`. Inspect rqi-segments using separate inspection group, each partition, first available offset. An early unknown record is expected; fetch later revisions or live subscribe **before** the run. For dashboard use upsert key `(sim_run_id, segment_id, direction_id)` and greatest revision; don't count each update as a new road.

## Frontend / backend contract

The authoritative strict schemas are `schemas/pass_observation.json` and `schemas/rqi_segment.json`; complete validated examples are `fixtures/valid/pass_observation.json` and `fixtures/valid/rqi_segment.json`. New event types are `pass_observation` and `rqi_segment` (the topic name is not the event type). See `config/reference-segments.dev.json` for truth-free map geometry. Map must show the synthetic-development label and PROPOSED parameters.

The RQI payload exposes `rqi`, `class`, heuristic `confidence`, evidence age/freshness fields, last observed score/class, explicit reasons, observed baseline/ratio, support counts, density, match quality, coverage, available score terms/weights and pass IDs. Null health penalties have zero available weights, not assumed healthy values. Speed evidence is mandatory; class is unknown without at least three independent vehicles in this dev profile. A score of zero is maximum proposed speed penalty, **not measured physical road roughness**. Aggregate latest revisions, not number of messages.

The browser must never get Kafka credentials; keep them private on the backend. Backend may consume/upsert processed scores and serve views, but cannot take over pass/RQI calculations outside Condense. Always age against payload expires_at; never display an expired cached score as fresh merely because no new message arrived. Confidence is a proposed heuristic, not a probability.

## Recovery and declared demo limits

Passes maintain state per run/asset/trip and use only prior same-road-type/direction portions, freezing the candidate-excluding median at entry. Re-entering creates another pass ID. Unsupported matched revisions fail closed; exact repeats are deduped and late/equal-time inputs ignored. Pass revisions in evidence replace older versions by pass ID; one latest eligible vote per asset prevents extra passes/messages inflating vehicle support.

Stops are excluded from moving statistics and coverage; stop time remains in elapsed statistics. Heading-change and supported grade/throttle climb checks can disqualify observations; missing grade/throttle/GPS evidence stays explicit and lowers evidence completeness. Full obstruction braking, speed-limit compatibility, known stop zones, health corroboration and class-specific calibration remain incomplete. Do not present this bounded demo as the full accepted spec.

Transient unmatched observations are omitted; long gaps split partial passes. Pending passes close on observed segment exit, long observed gap, or configured terminal progress (terminal outputs marked partial). No wall-clock session timeout/late revision processor is implemented. Unobserved short segments are not invented. Partials need adequate moving coverage; partial recovery passes cannot clear a prior problem. Reference history excludes slow candidates, partial passes and supported climbs. Initial unsupported baseline remains unknown rather than using 90 km/h as a default.

Evidence may have two or more physical partitions. Every pass output and publisher traffic/control copy is explicitly written to partition 0. That partition is the single ordered aggregation stream; other evidence partitions must remain unused. The RQI worker checks every nonzero partition on assignment and heartbeat and rejects any nonzero low/end/committed offset or delivered record there. This is an intentional bounded demo ordering constraint, not a one-partition-topic requirement. Never manually publish evidence to another partition. Updating both pass and publisher writers is required; RQI output still uses segment-key routing normally. Source clocks and traffic can arrive before derived passes; late arriving evidence reevaluates stored passes. Clocks advance ageing on explicit scenario time, not unknown wall-clock input watermark. `ended` is **not** a downstream completion barrier. No wall-clock RQI emission heartbeat is implemented: source controls drive fresh evaluations; consumers must enforce expires_at even while the source is paused. Full event-time watermarks, arbitrary revision/reordering, stretches and hazard inference remain future work; route/SLA decisions are implemented in the decide role. Stretch ID is explicitly null with atomic_segment_only reason.

Both roles reconstruct committed history from zero, emit no committed-prefix outputs, and publish all per-input outputs before sync commit. Multiple outputs can duplicate if a crash occurs between delivery and commit; IDs/revisions are deterministic for an unchanged ordered input and profile. Deduplicate/upsert them. Each input partition stops at 100,000 records; no silent eviction/checkpoint or exactly-once guarantee. RQI aggregate state stays in the one evidence partition. Preserve fixed layout/history; use one replica initially.

Implementation verification included local checks; subsequent user logs now confirm live pass generation and HW_SLOW poor/HW_RECOVERY good/approach unknown outputs. The full HW_SLOW revision 17 JSON was user-fetched and the backend has live processed data. The latest rerouting frontend walkthrough remains open. Focused checks cover S1, unknown/dense traffic, late traffic, independent vehicles/duplicates, expiry and replay/delivery failure. Next operator check is the latest RQI payload and frontend materialization, not another scoring installation.
