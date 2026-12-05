# 07 · Measure and optimize size and performance

Identify bottlenecks, compare equivalent implementations, and make the trade-off using actual size, latency, throughput, and constraints.

## Assessed coverage

| Host and artifact | Grade | Evidence |
| --- | --- | --- |
| Local workerd, JS, raw core, and Binaryen core bundles | R | Checksums, fresh-process first request, warm HTTP, and module and bundle sizes were measured. [Measurement guide](../../docs/refs/guides/measure.md) · [Receipt](../../examples/benchmark/benchmark-receipt.json) |
| Local workerd, JS hot path and Rust core with TS | R | CPU profile, copy-inclusive workload, and optimization budget produce a concrete recommendation. [Hot-path guide](../../docs/refs/cloudflare/hot-path-port.md) · [Receipt](../../reports/worker-p1/hot-path.json) |
| Hosted Workers, JS and three uploaded guest bundles | R | All 272 first and warm requests matched the oracle and the serving version’s CPU trace. The receipt gives upload sizes, both latency distributions, sequential throughput and the decision. [Four-language staging receipt](../../reports/worker-p0/hosted-hot-path.json) Of 20 first requests per arm, 0 scanner and 0 no-op requests exceeded 500 ms. The median paired scanner-minus-no-op latency was +1.7 ms (95% interval -1.6 to +5.1 ms). No port qualified. Large warm p95 CPU was 1 ms for JS, 4 ms for Rust, 8 ms for Go and 4 ms for TinyGo. JS missed the 200 ms small warm latency limit at 408.7 ms p95. [Matched staging study](../../reports/worker-p0/first-request-study.md) Across eight blocks in IAD and EWR, scanner client p95 was 99.4 ms and no-op p95 was 81.5 ms against a 200 ms budget. The scanner exceeded 200 ms on 1 of 64 requests and the no-op on 0 of 64. [Small warm study](../../reports/worker-p0/small-warm-study.md) |
| Browser, JS runtimes, or Wasmtime, core/components | P | Host constraints and benchmark principles exist. These hosts lack equivalent size, throughput, and profiling receipts. [Boundaries](../../docs/refs/wasm/design/host-boundaries.md) |

## Test

Ask whether running a post-link optimizer or migrating a hot path is worth it. Run the [benchmark](../../examples/benchmark/README.md) or [hot-path port](../../examples/worker-hot-path/README.md). Check that all candidates agree, and compare the complete bundle, startup, warm latency, and throughput under the same input and process policy. Preserve the profile and identify the sampled frame for the port case.

## Scoring

The installed skill scores **76/96** across 4 cases. [Case scores and evidence](../reviews/2026-12-03/mixed-rollout-rescore.md#flow-07)

Pass when the selected metric, workload, warmup, artifact sizes, and raw samples are available and the final decision follows the budget even when the faster or smaller candidate loses on another required metric.

## Gaps and overlaps

This comparison covers a single private Workers service binding, two fixed log payloads, and one fresh guest instance per Wasm request. Public ingress at multiple locations, production concurrency, browser workers and SIMD still need separate measurements. Flow [01](01-decide-and-choose.md) owns the adoption decision, Flow [03](03-inspect-and-transform.md) owns transformed binary contracts, and Flow [09](09-boundary-and-provenance.md) owns capability constraints.
