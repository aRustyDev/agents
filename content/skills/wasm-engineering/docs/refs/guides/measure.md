---
type: Workflow
title: Measure Wasm size, first-request latency, and warm throughput
description: Compare a JavaScript baseline with raw and optimized core Wasm under local Wrangler while asserting
  identical results.
tags:
- cloudflare-workers
- wasm
- benchmarking
- binaryen
- workerd
status: stable
x-wasm-stage: distilled
sources:
- resource: https://developers.cloudflare.com/workers/runtime-apis/performance/
  id: s1
  x-wasm-source-id: src-f3652859f8f50221
- resource: https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/
  id: s2
  x-wasm-source-id: src-de2079a550dd332f
- resource: https://github.com/WebAssembly/binaryen/releases/tag/version_133
  id: s3
  x-wasm-source-id: src-4f2e96b988d9c4e9
- resource: https://github.com/bytecodealliance/wasm-tools/releases/tag/v1.264.0
  id: s4
  x-wasm-source-id: src-487faf0bde65e3d5
x-wasm-id: 3448154d-d557-43b6-9e05-79c226b390a9
id: 3448154d-d557-43b6-9e05-79c226b390a9
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T14:22:08+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
x-wasm-word-count: 244
x-wasm-outbound-links:
- https://developers.cloudflare.com/workers/runtime-apis/performance/
- https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/
- https://github.com/WebAssembly/binaryen/releases/tag/version_133
- https://github.com/bytecodealliance/wasm-tools/releases/tag/v1.264.0
x-wasm-backlinks:
- source: cloudflare/hot-path-port.md
  id: c5413e9a-b9f1-4102-8079-f282e008ad25
  line: 8
- source: guides/index.md
  id: null
  line: 4
- source: refined/performance-evidence.md
  id: ed15eb20-5b85-4c52-a4c7-6c3a3e413cc5
  line: 6
verified:
- by: process:local-workerd-benchmark
  at: '2026-12-03T14:26:09+00:00'
---

# Measure Wasm size, first-request latency, and warm throughput

Use the same workload and verify the output before comparing JavaScript with Wasm. The local fixture compares wrapping `i32` arithmetic in JavaScript, core Wasm assembled from WAT, and that module optimized with Binaryen `-O3`. Each HTTP request checks one million iterations against the same expected checksum. A real workload should also account for interface crossings, string and buffer copies, allocation, and initialization. [^s2] [^s3] [^s4]

1. Assemble and validate the baseline and optimized binaries with `wasm-tools`. Compare their byte sizes and the emitted Worker bundles. Keep custom metadata policy consistent so debug names do not dominate a small size measurement. [^s3] [^s4]
2. Use a fresh process per first-request sample. Capture process start to readiness separately from request latency. Warm up before measuring sustained throughput, retain the individual trials, and record concurrency, host, compatibility settings, toolchain versions, and exact input. [^s1]
3. Under deployed Workers, `performance.now()` and `Date.now()` advance after I/O, so pure compute timed between calls can appear to take zero. Use local workerd timers or a client monotonic clock for local measurements and Workers CPU profiling for a deployed CPU profile. [^s1]

Run `npm ci` and `npm run benchmark` in `examples/benchmark/` with `wasm-tools` 1.264.0 and Binaryen 133. `benchmark-receipt.json` records the macOS arm64 run on Node.js 26.14.0, Wrangler 4.170.0, and workerd 1.20261129.1 with compatibility date `2026-12-01`. It includes emitted bundle sizes, first-request times, and warm local HTTP throughput. Use these observations for this workload and host configuration. [^s1] [^s3] [^s4]

Use the [Workers hot-path workflow](../cloudflare/hot-path-port.md) to start from a sampled JavaScript profile and assess the end-to-end port, including guest initialization, copies, and the emitted bundle.

[^s1]: [Workers performance and timers](https://developers.cloudflare.com/workers/runtime-apis/performance/)
[^s2]: [Wasm in JavaScript Workers](https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/)
[^s3]: [Binaryen 133 release](https://github.com/WebAssembly/binaryen/releases/tag/version_133)
[^s4]: [wasm-tools 1.264.0 release](https://github.com/bytecodealliance/wasm-tools/releases/tag/v1.264.0)
