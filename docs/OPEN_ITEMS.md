# Platform integration gates — updated 29 November 2026 (IST)

See [STATUS.md](STATUS.md) for the full work split and evidence boundaries.

## Established

- Python 3.12.14 development runtime was shown in the user’s Condense terminal screenshot.
- Root Dockerfile runs `python -m adapters.condense.worker`; requirements pin confluent-kafka 2.16.0.
- User-supplied screenshots show road-qi 0.0.1 built and published as a Transform; a later deployed instance shows Error. Missing-Dockerfile discovery is no longer the active blocker. Exact remote build-root correction was not independently verified.
- The JSON variable template in deploy/condense matches the sample downloaded from the application editor. Successful live import is not yet confirmed.

## Open gates

1. Friend is setting up Kafka (user-reported). Confirm broker endpoint accessible inside Condense, protocol/authentication and exact assigned resource prefix. Determine approved topic and group permissions; choose/provision distinct raw and normalized topics. Never infer prefix from display name.
2. Import application variable declarations via Add Variables > Upload JSON. Check preview/save behavior, preserve built-in title, and ensure all worker-required fields reach the running instance. If the platform requires a new version, publish/select 0.0.2. Keep actual values private.
3. Inspect runtime logs to determine the existing Error. Missing variables are plausible, not confirmed. Prove one synthetic raw-position event becomes a normalized output with identity/time preserved.
4. Add simulator Kafka ingress; the current generator writes local files only. Verify external producer connectivity separately from the worker’s internal broker endpoint.
5. Confirm multi-topic IO, native geospatial wheels, termination/restart behavior, resource limits and connector counting. Build success alone does not verify those.
6. Prove reachable durable state/storage (or supported platform state) and restart/replay consistency before deploying stateful scoring. Establish downstream BFF consumer access. The current stateless normalization worker cannot establish stateful recovery.

Initial contracts, deterministic fixtures and directed matching core are implemented; see CONTRACTS_AND_MATCHING.md. Remaining contracts and journey/slowdown code can progress while these gates are resolved. New jsonschema/pyproj dependencies and packaged schemas require a fresh Condense image build; do not assume 0.0.1 contains them. Keep core processing on Condense and preserve the accepted build-spec scope. Code changes require synchronization and a new build/publication; local edits do not update a deployed image.

Official workflow reference: https://docs.zeliot.in/condense/condense-app-getting-started/applications
