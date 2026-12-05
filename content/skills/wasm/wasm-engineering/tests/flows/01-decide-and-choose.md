# 01 · Decide whether to use Wasm and choose a toolchain

Choose a source language, target, and host contract. For an existing application, identify the measured bottleneck and the condition under which the application should keep its current implementation.

## Assessed coverage

| Host and artifact | Grade | Evidence |
| --- | --- | --- |
| Local workerd, JS baseline and Rust core plus JS | R | A CPU profile identified the example hot path. The full request comparison supported keeping JS under the example budget. [Hot-path guide](../../docs/refs/cloudflare/hot-path-port.md) · [Receipt](../../reports/worker-p1/hot-path.json) |
| Workers, Go/TinyGo glue or generated Rust Worker | G | Each primary route names a target and lifecycle. Build receipts support their feasibility for the fixture. [Skill entry](../../SKILL.md) |
| Browser, JS runtime, and standalone targets | G | Host and secondary compiler guides give artifact-specific questions and verification steps. [Host selection](../../docs/refs/wasm/hosts.md) · [Toolchains](../../docs/refs/wasm/toolchains.md) |

## Test

Ask whether a slow TypeScript Worker should move UTF-8 log scanning to Wasm. Supply a request workload and budgets. From the skill entry, follow the profile-and-port route. Run the [hot-path example](../../examples/worker-hot-path/README.md), identify the sampled frame, and use the correctness and latency receipts to make the recommendation. Ask separately how to add an ordinary JS route with no Wasm decision and check that it goes to the normal Worker workflow.

## Scoring

The installed skill scores **53/72** across 3 cases. [Case scores and evidence](../reviews/2026-12-03/installed-rescore.md#flow-01)

Award the case a pass when it names the bottleneck, compares viable hosts and targets, and defines the benchmark threshold or host constraint that decides the recommendation. Use the criteria to score route selection separately from the recommendation and benchmark evidence.

## Gaps and overlaps

Comparative Go, TinyGo, Rust, and secondary compiler experiments on the same workload are missing. Flow [07](07-measure-and-optimize.md) owns the measurement procedure and Flow [02](02-build-and-package.md) owns compilation mechanics.
