---
type: Evidence Synthesis
title: Interpreting Wasm performance evidence
description: Distinguish binary size, bundle size, first request latency, and warm throughput.
tags:
- benchmark
- wasm-opt
- workerd
- observability
status: stable
x-wasm-stage: refined
sources:
- resource: https://developers.cloudflare.com/workers/runtime-apis/performance/
  id: timers
  x-wasm-source-id: src-f3652859f8f50221
- resource: https://github.com/WebAssembly/binaryen
  id: binaryen
  x-wasm-source-id: src-0973b8e9b71fb52c
x-wasm-id: ed15eb20-5b85-4c52-a4c7-6c3a3e413cc5
id: ed15eb20-5b85-4c52-a4c7-6c3a3e413cc5
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T14:26:09+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
x-wasm-word-count: 88
x-wasm-outbound-links:
- https://developers.cloudflare.com/workers/runtime-apis/performance/
- https://github.com/WebAssembly/binaryen
x-wasm-backlinks:
- source: refined/index.md
  id: null
  line: 8
---

# Interpreting Wasm performance evidence

Binaryen transforms a Wasm artifact. The size of that artifact and the size of its complete Wrangler bundle measure different outputs. Hold the workload, request assertions, flags, and tool versions fixed when comparing runs. [^binaryen]

The [measurement fixture](../guides/measure.md) compares JavaScript, raw Wasm, and optimized Wasm in fresh local workerd processes. Its first completed HTTP request includes local request overhead. Warm throughput includes the loopback HTTP path. Overhead, timer semantics, and isolate lifecycle are relevant when interpreting reports from hosted Workers. [^timers]

Captured records include [timers](../captured/src-f3652859f8f50221.md), [binaryen](../captured/src-0973b8e9b71fb52c.md).

[^timers]: [Workers performance and timers](https://developers.cloudflare.com/workers/runtime-apis/performance/)
[^binaryen]: [Binaryen upstream](https://github.com/WebAssembly/binaryen)
