# AI assistance disclosure

## 28 November 2026 — normalization deployment preparation

- Tool: OpenAI ChatGPT/Codex. Produced Kafka normalization worker, explicit environment validation, Python 3.12 Dockerfile, pinned worker dependency, restricted Docker context and five additional tests/documentation.
- Nine local unittest cases passed. New tests use mocks for Kafka: successful delivery before commit, no commit on unconfirmed delivery, invalid-record policy, identity/time preservation and prefix/config validation. This does not establish actual broker behavior.
- User confirmed Python 3.12.14 and the original four tests/dry-run simulator inside Condense development environment. Docker image build, dependency install and live Kafka ingress/egress remain unverified. Dependency release existence checked against https://pypi.org/project/confluent-kafka/2.16.0/ .

## 28 November 2026 — initial implementation

- Tool: OpenAI ChatGPT/Codex.
- Produced: technology recommendation, reviewed/revised build-spec portions at the team's direction, initial Python project files, synthetic S1 scenario, offline generator, position checks, tests and setup/integration documentation.
- Validation: four standard-library unittest cases run locally covering reproducibility and cross-run identity, global ordering, cruise/slowdown/recovery and distance-time consistency, separation of ground truth, and rejection of invalid input. CLI dry-run export checked separately.
- Limits: no deployed Condense test, Kafka publish, dependency compatibility/lockfile verification, real-road accuracy experiment, API or UI test yet. Synthetic results do not establish physical road-condition accuracy.
