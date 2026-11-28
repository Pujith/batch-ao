# AI assistance disclosure

## 28 November 2026 — initial implementation

- Tool: OpenAI ChatGPT/Codex.
- Produced: technology recommendation, reviewed/revised build-spec portions at the team's direction, initial Python project files, synthetic S1 scenario, offline generator, position checks, tests and setup/integration documentation.
- Validation: four standard-library unittest cases run locally covering reproducibility and cross-run identity, global ordering, cruise/slowdown/recovery and distance-time consistency, separation of ground truth, and rejection of invalid input. CLI dry-run export checked separately.
- Limits: no deployed Condense test, Kafka publish, dependency compatibility/lockfile verification, real-road accuracy experiment, API or UI test yet. Synthetic results do not establish physical road-condition accuracy.
