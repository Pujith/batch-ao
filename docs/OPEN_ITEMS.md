# Platform integration gates

No Condense entrypoint/API has been guessed or implemented. Resolve these while the local simulator and core are developed:

1. In Applications, inspect Create Application and a Python/custom Transform starter or connected repository flow. Identify the actual main function/process, Docker build context and dependency mechanism.
2. Confirm supported Python version, native wheels for confluent-kafka/Shapely/pyproj and whether dependencies can be installed during the build.
3. Identify environment variable **names** for broker/authentication, assigned topic/resource prefix, source/output topic bindings and shutdown behaviour. Keep values out of screenshots and chat.
4. Verify multi-topic IO, durable state/storage or reachable PostgreSQL, restart/replay semantics, resource limits and what counts as a connector.
5. Deploy one normalized position -> output proof before implementing broader stages. Establish how BFF consumers can reach output topics.
6. Pin dependencies and publish a version only after the actual template works. New local code must be synced to the connected Git repository before Condense can build it; a local file change alone does not update the remote.

Official Applications workflow checked 28 November 2026: https://docs.zeliot.in/condense/condense-app-getting-started/applications

Applications holds custom source/build/publish workflows. Published transforms/connectors are then deployed into pipeline flows. The exact workspace UI/permissions may differ; inspect the visible controls before proceeding.
