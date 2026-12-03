---
type: Workflow
title: Profile and port a JavaScript Workers hot path to Wasm
description: Profile a TypeScript baseline, verify the Rust port, and evaluate local latency and bundle budgets.
tags:
- cloudflare-workers
- profiling
- benchmark
- rust
- performance
status: stable
x-wasm-stage: distilled
sources:
- resource: https://developers.cloudflare.com/workers/observability/dev-tools/cpu-usage/
  id: profile
- resource: https://developers.cloudflare.com/workers/runtime-apis/performance/
  id: timers
  x-wasm-source-id: src-f3652859f8f50221
- resource: https://github.com/WebAssembly/binaryen
  id: binaryen
  x-wasm-source-id: src-0973b8e9b71fb52c
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T15:27:40+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
verified:
- by: process:worker-p1-hot-path-local-workerd
  at: '2026-12-03T15:33:56+00:00'
x-wasm-id: c5413e9a-b9f1-4102-8079-f282e008ad25
id: c5413e9a-b9f1-4102-8079-f282e008ad25
x-wasm-word-count: 211
x-wasm-outbound-links:
- https://developers.cloudflare.com/workers/observability/dev-tools/cpu-usage/
- https://developers.cloudflare.com/workers/runtime-apis/performance/
- https://github.com/WebAssembly/binaryen
x-wasm-backlinks:
- source: cloudflare/index.md
  id: null
  line: 12
- source: guides/measure.md
  id: 3448154d-d557-43b6-9e05-79c226b390a9
  line: 12
---

# Profile and port a JavaScript Workers hot path to Wasm

1. Capture a local workerd CPU profile while exercising the JavaScript workload. Find the named CPU frame before choosing what to port. Record the input sizes and keep the profiling run separate from the timing run. For hosted Workers, use the documented profiling tools instead of timing pure CPU work with the Worker clock. [^profile] [^timers]
2. Keep the byte input and expected result constant. The example counts lines starting with the ASCII prefix `WARN ` in a UTF-8 payload, including a final record without a newline. Its Rust port copies the bytes into request-local linear memory and calls the guest export. Measure the full loopback HTTP request, including that copy, initialization, and response parsing. [^timers]
3. Compare JavaScript, raw Wasm, and the Binaryen build. Use fresh processes for first-request measurements and warm persistent HTTP connections for latency and throughput. Count the emitted JavaScript and Wasm upload bytes. Compare imports, exports, and named custom sections after optimization. Whether the Wasm path meets the budget is a result of the experiment. [^binaryen]

Run `python3 tools/worker_p1.py hot-path .cache/p1-receipts --install` from the skill root with the Rust target, `wasm-tools`, and Binaryen available. The runner records raw samples, a DevTools CPU profile, and the decision against its example budget. Review [general measurement guidance](../guides/measure.md) before applying the result to another workload.

[^profile]: [Workers CPU profiling](https://developers.cloudflare.com/workers/observability/dev-tools/cpu-usage/)
[^timers]: [Workers performance and timers](https://developers.cloudflare.com/workers/runtime-apis/performance/)
[^binaryen]: [Binaryen](https://github.com/WebAssembly/binaryen)
