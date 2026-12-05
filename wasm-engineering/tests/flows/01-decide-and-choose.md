# 01 · Decide whether to use Wasm and choose a toolchain

Choose a source language, target, and host contract. For an existing application, identify the measured bottleneck and the condition under which the application should keep its current implementation.

## Assessed coverage

| Host and artifact | Grade | Evidence |
| --- | --- | --- |
| Local workerd, JS baseline and Rust core plus JS | R | A CPU profile identified the example hot path. The full request comparison supported keeping JS under the example budget. [Hot-path guide](../../docs/refs/cloudflare/hot-path-port.md) · [Receipt](../../reports/worker-p1/hot-path.json) |
| Dedicated hosted Workers, JS and three guest modules with TS | R | **None of the three ports qualified.** Large warm p95 was 2 ms CPU and 135.1 ms client latency for JS, 6 ms CPU and 136.1 ms client latency for Rust, 15 ms CPU and 137.0 ms client latency for Go, and 4 ms CPU and 138.9 ms client latency for TinyGo. Rust and TinyGo met all absolute budgets. Neither cleared the large-request improvement gates. Two of four JS first requests exceeded 500 ms. The slowest took 666 ms on an isolate serving its 24th scan. [Four-language staging receipt](../../reports/worker-p0/hosted-hot-path.json) No port qualified. Large warm p95 CPU was 1 ms for JS, 4 ms for Rust, 8 ms for Go and 4 ms for TinyGo. JS missed the 200 ms small warm latency limit at 408.7 ms p95. The original JS version exceeded 500 ms on 0 of its four first requests in this run. Its first-request p95 was 117.3 ms. [Matched staging study](../../reports/worker-p0/first-request-study.md) The small warm JS/no-op investigation scopes the latency finding to its measured path. The four-language port decision remains based on its original CPU and latency gates. [Small warm study](../../reports/worker-p0/small-warm-study.md) |
| Browser, JS runtime, and standalone targets | G | Host and secondary compiler guides give artifact-specific questions and verification steps. [Host selection](../../docs/refs/wasm/hosts.md) · [Toolchains](../../docs/refs/wasm/toolchains.md) |

## Test

Ask whether a slow TypeScript Worker should move UTF-8 log scanning to Wasm. Supply a request workload and budgets. From the skill entry, follow the profile-and-port route. Run the [hot-path example](../../examples/worker-hot-path/README.md), identify the sampled frame, and use the correctness and latency receipts to make the recommendation. Ask separately how to add an ordinary JS route with no Wasm decision and check that it goes to the normal Worker workflow.

## Scoring

The installed skill scores **59/72** across 3 cases. [Case scores and evidence](../reviews/2026-12-03/mixed-rollout-rescore.md#flow-01)

Award the case a pass when it names the bottleneck, compares viable hosts and targets, and defines the benchmark threshold or host constraint that decides the recommendation. Use the criteria to score route selection separately from the recommendation and benchmark evidence.

## Gaps and overlaps

This comparison covers a single private Workers service binding, two fixed log payloads, and one fresh guest instance per Wasm request. Reused guests, generated Rust handlers, and secondary compilers need separate comparisons. Flow [07](07-measure-and-optimize.md) owns the measurement procedure and Flow [02](02-build-and-package.md) owns compilation mechanics.
