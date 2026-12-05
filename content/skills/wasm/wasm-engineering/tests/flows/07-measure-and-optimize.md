# 07 · Measure and optimize size and performance

Identify bottlenecks, compare equivalent implementations, and make the trade-off using actual size, latency, throughput, and constraints.

## Assessed coverage

| Host and artifact | Grade | Evidence |
| --- | --- | --- |
| Local workerd, JS, raw core, and Binaryen core bundles | R | Checksums, fresh-process first request, warm HTTP, and module and bundle sizes were measured. [Measurement guide](../../docs/refs/guides/measure.md) · [Receipt](../../examples/benchmark/benchmark-receipt.json) |
| Local workerd, JS hot path and Rust core with TS | R | CPU profile, copy-inclusive workload, and optimization budget produce a concrete recommendation. [Hot-path guide](../../docs/refs/cloudflare/hot-path-port.md) · [Receipt](../../reports/worker-p1/hot-path.json) |
| Hosted Workers, uploaded Wasm bundle | G | The guides route hosted profiling, published timing semantics, and rollout comparisons. [Hot-path guide](../../docs/refs/cloudflare/hot-path-port.md) · [Release guide](../../docs/refs/cloudflare/release-and-observe.md) |
| Browser, JS runtimes, or Wasmtime, core/components | P | Host constraints and benchmark principles exist. These hosts lack equivalent size, throughput, and profiling receipts. [Boundaries](../../docs/refs/wasm/design/host-boundaries.md) |

## Test

Ask whether running a post-link optimizer or migrating a hot path is worth it. Run the [benchmark](../../examples/benchmark/README.md) or [hot-path port](../../examples/worker-hot-path/README.md). Check that all candidates agree, and compare the complete bundle, startup, warm latency, and throughput under the same input and process policy. Preserve the profile and identify the sampled frame for the port case.

## Scoring

The installed skill scores **67/96** across 4 cases. [Case scores and evidence](../reviews/2026-12-03/installed-rescore.md#flow-07)

Pass when the selected metric, workload, warmup, artifact sizes, and raw samples are available and the final decision follows the budget even when the faster or smaller candidate loses on another required metric.

## Gaps and overlaps

No hosted production measurements, browser worker and SIMD trade-off benchmarks, or cross-language benchmark matrix are recorded. Flow [01](01-decide-and-choose.md) owns the adoption decision, Flow [03](03-inspect-and-transform.md) owns transformed binary contracts, and Flow [09](09-boundary-and-provenance.md) owns capability constraints.
