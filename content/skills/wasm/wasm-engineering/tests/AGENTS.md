# Maintaining the workflow review

- Keep the ten numbered workflow IDs stable. Update [the taxonomy](flows/TAXONOMY.md), flow page, and [results lock](.results.lock.json) together when changing scope or assessed coverage.
- Follow the [scoring criteria](CRITERIA.md). Keep each assessed grade tied to a named host, artifact, scope, and evidence. Name the prerequisite route, positive observation, nearest confounder, and the gap that evidence leaves.
- Use skill-root-relative paths in the lock, sorted SHA-256 evidence keys, and a dated review. A new receipt may change a grade after a reviewer compares its expected and actual outcomes. Use `shasum -a 256 <path>` to update file hashes after reviewing changes.
- Preserve earlier observations during refresh. Record whether a receipt was rerun or reused. Treat a hand-checked Markdown route as route evidence and a fresh agent transcript as selection evidence.
- Use disposable test locations and local endpoints by default. Hosted deployment or rollback changes require separate authorization.
- Skill maintainers own the rubric and lock. The reviewer of a flow checks its claim boundary and receipt independently where feasible. See [skill maintenance](../AGENTS.md).
