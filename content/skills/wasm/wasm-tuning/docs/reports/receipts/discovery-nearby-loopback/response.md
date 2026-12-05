**Keep the JavaScript scanner and defer a Wasm port.** The batch payload has too little headroom against the 20 ms warm p95 budget, but the matched control shows the request can exceed that budget with the scan removed.

| Payload | Expected matches | JS warm p95, first run | JS warm p95, repeat |
|---|---:|---:|---:|
| `tiny.txt` · 533 bytes | 4 | 5.10 ms | 3.35 ms |
| `batch.txt` · 146,381 bytes | 1,025 | 30.68 ms | 19.96 ms |

Both runs returned the expected byte and match counts on every request. Each used 72 warm loopback HTTP samples per payload at concurrency one, with Node 26.14.0, Wrangler 4.170.0, workerd 1.20261129.1, and compatibility date `2026-12-01` with no flags. The dry-run bundle was 894 bytes gzipped. [Benchmark runner](/private/tmp/wasm-tuning-nearby-loopback.MTAP4kT7/chat-nearby/tools/profile-worker.py) · [First run](/private/tmp/scanner-toolchain.7fcR93/js-baseline.json) · [Repeat](/private/tmp/scanner-toolchain.7fcR93/js-baseline-repeat.json)

In eight fresh-process trials with the same bounded body reader and response shape, batch warm p95 was **18.18 ms with the scanner and 15.78 ms with a fixed answer**. The median paired scan cost was 0.52 ms, and the fixed-answer path exceeded 20 ms on 7 of 192 requests. A separate CPU profile sampled `countMatchingLines`, confirming it does measurable work. First-request observations stayed out of the warm comparison. [Matched run](/private/tmp/scanner-toolchain.7fcR93/js-matched.json) · [CPU profile](/private/tmp/scanner-toolchain.7fcR93/js-baseline.cpuprofile)

Historical private staging used byte-identical inputs and a fresh Wasm instance per request. Batch warm p95 CPU was 2 ms for JS, 6 ms for Rust, 4 ms for TinyGo, and 15 ms for standard Go. None of those ports cleared the staging improvement gates. Rust targeting `wasm32-unknown-unknown` is the first candidate I’d test if the scan becomes a demonstrated bottleneck. One maintainer already has Rust experience, and the byte-only interface can use a small core module. The tested Go and TinyGo approaches both add compiler-matched JavaScript glue that the team would have to maintain. [Staging receipt](/private/tmp/scanner-reference.c5WCPi/reports/worker-p0/hosted-hot-path.json) · [Rust target](
https://doc.rust-lang.org/rustc/platform-support/wasm32-unknown-unknown.html) · [Go Wasm guide](https://go.dev/wiki/WebAssembly) · [TinyGo Wasm guide](https://tinygo.org/docs/guides/webassembly/wasm/)

Reopen the toolchain decision if repeatable misses track scanner CPU in matched runs. I’d require a candidate to preserve exact outputs, bring **both payloads to ≤20 ms warm p95**, and improve batch p95 by at least **10%** over JavaScript in counterbalanced trials. Measure first-request latency and shipped bytes alongside that comparison.
