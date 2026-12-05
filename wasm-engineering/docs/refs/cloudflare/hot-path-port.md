---
type: Workflow
title: Profile and port a JavaScript Workers hot path to Wasm
description: Profile a Workers log scan and compare JavaScript, Rust, Go, and TinyGo against request CPU and latency
  budgets.
tags:
- cloudflare-workers
- profiling
- benchmark
- rust
- performance
- go
- tinygo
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
- resource: https://developers.cloudflare.com/workers/observability/profiling-in-production/
  id: deployed-profile
- resource: urn:wasm-engineering:receipts:hosted-four-language-hot-path
  id: staging-scan
- resource: urn:wasm-engineering:receipts:hosted-first-request
  id: matched-first
- resource: urn:wasm-engineering:receipts:hosted-small-warm
  id: small-warm
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T22:50:39+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
verified:
- by: process:worker-p1-hot-path-local-workerd
  at: '2026-12-03T15:33:56+00:00'
- by: process:hosted-four-language-hot-path
  at: '2026-12-03T21:22:49+00:00'
- by: process:matched-first-request-staging-replay
  at: '2026-12-03T22:25:54+00:00'
- by: process:hosted-small-warm-replay
  at: '2026-12-03T22:50:39+00:00'
x-wasm-id: c5413e9a-b9f1-4102-8079-f282e008ad25
id: c5413e9a-b9f1-4102-8079-f282e008ad25
x-wasm-word-count: 837
x-wasm-outbound-links:
- https://developers.cloudflare.com/workers/observability/dev-tools/cpu-usage/
- https://developers.cloudflare.com/workers/runtime-apis/performance/
- https://github.com/WebAssembly/binaryen
- https://developers.cloudflare.com/workers/observability/profiling-in-production/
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

## Choose a language on hosted Workers

Freeze the inputs, budget and decision rule before timing. From the skill root, follow `examples/worker-hot-path/README.md` for the four-language preflight and private staging run. The common TypeScript handler reads each body and returns its byte length and match count. Compare JS with a Rust `wasm32-unknown-unknown` module, a Go `js/wasm` command, and a TinyGo `wasm` reactor. The two Go builds ship their compiler's JS glue. Include Wasm initialization and memory copies in every measured request. [^staging-scan]

Use the small and large oracle results to catch wrong output or a misrouted version. Join each timed request to a Cloudflare CPU event by trial label and version ID. Measure end-to-end latency at the private client. Examine first requests separately and use isolate ordinals to identify reuse. Inspect a separate sampled baseline CPU profile for attribution. Apply the predeclared absolute limits and the minimum improvement over JS before choosing a port. Restore the original traffic assignment and read back its D1 record. [^staging-scan] [^deployed-profile]

**None of the three ports qualified.** Large warm p95 was 2 ms CPU and 135.1 ms client latency for JS, 6 ms CPU and 136.1 ms client latency for Rust, 15 ms CPU and 137.0 ms client latency for Go, and 4 ms CPU and 138.9 ms client latency for TinyGo. Rust and TinyGo met all absolute budgets. Neither cleared the large-request improvement gates. Two of four JS first requests exceeded 500 ms. The slowest took 666 ms on an isolate serving its 24th scan. This comparison covers a single private Workers service binding, two fixed log payloads, and one fresh guest instance per Wasm request. The separate hosted profile sampled only an idle frame. Use the per-request trace CPU for the comparison. [^staging-scan]

## Investigate a first-request budget miss

Match the path before changing languages. Send the same body through one handler and switch between the scanner and a fixed-answer no-op after the bounded read. Echo the selected arm. On an untimed control body of the same size, require different answers to show that the scanner actually ran. Counterbalance first requests across activations and keep warm requests separate. Record client latency, request CPU, available Worker wall time, scan ordinal and colo. Compare paired differences and the uncertainty in the fraction exceeding the budget. [^matched-first]

Of 20 first requests per arm, 0 scanner and 0 no-op requests exceeded 500 ms. The median paired scanner-minus-no-op latency was +1.7 ms (95% interval -1.6 to +5.1 ms). Neither matched arm reproduced the historical miss. The 20 observations per arm give a descriptive 95% upper bound of 16.1% on the exceedance rate. Both original misses were in ARN and all matched pairs were in CDG. The original two outliers remain unattributed. The original JS version exceeded 500 ms on 0 of its four first requests in this run. Its first-request p95 was 117.3 ms. No port qualified. Large warm p95 CPU was 1 ms for JS, 4 ms for Rust, 8 ms for Go and 4 ms for TinyGo. JS missed the 200 ms small warm latency limit at 408.7 ms p95. Apply the language gates to the original four versions in their own timing cohort. See `reports/worker-p0/first-request-study.md` for all four verdicts. [^matched-first]

## Trace a warm request across the private binding

For a small warm latency miss, time the enclosing client call, the Node proxy and the serving Worker. From the skill root, follow the small warm procedure in `examples/worker-hot-path/README.md`. Match both arms to the same payload and response shape. Join the trial label to its versioned Worker event. Use nested proxy spans from a single clock to determine whether preparation, waiting for response headers, or draining the upstream body exceeded the budget. Keep first requests and warmups outside the warm comparison. [^small-warm]

Across eight blocks in IAD and EWR, scanner client p95 was 99.4 ms and no-op p95 was 81.5 ms against a 200 ms budget. The scanner exceeded 200 ms on 1 of 64 requests and the no-op on 0 of 64. On the one slow scanner request, the binding round trip alone took 202.7 ms. [^small-warm]

[^profile]: [Workers CPU profiling](https://developers.cloudflare.com/workers/observability/dev-tools/cpu-usage/)
[^timers]: [Workers performance and timers](https://developers.cloudflare.com/workers/runtime-apis/performance/)
[^binaryen]: [Binaryen](https://github.com/WebAssembly/binaryen)
[^deployed-profile]: [Cloudflare production profiling](https://developers.cloudflare.com/workers/observability/profiling-in-production/)
[^staging-scan]: Hosted measurement and version readback at `reports/worker-p0/hosted-hot-path.json`.

[^matched-first]: Staging trial labels, versioned CPU events, matched controls, decision and recovery at `reports/worker-p0/hosted-first-request.json`.

[^small-warm]: Warm block samples, exact trial joins, local delayed-span controls and staging recovery in `reports/worker-p0/hosted-small-warm.json`.
