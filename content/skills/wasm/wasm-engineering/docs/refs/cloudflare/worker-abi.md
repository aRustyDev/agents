---
type: Workflow
title: Pass owned UTF-8 buffers between TypeScript and core Wasm in Workers
description: Manage linear memory across allocation, growth, and guest errors on local workerd.
tags:
- cloudflare-workers
- rust
- wasm
- abi
- memory
status: stable
x-wasm-stage: distilled
sources:
- resource: https://webassembly.github.io/spec/js-api/
  id: js
  x-wasm-source-id: src-a31e2c40cff8095c
- resource: https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/
  id: workers
  x-wasm-source-id: src-de2079a550dd332f
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T15:12:05+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
verified:
- by: process:worker-abi-local-workerd
  at: '2026-12-03T15:16:47+00:00'
x-wasm-id: d2574835-4933-4ebf-87c3-233eb1e7df98
id: d2574835-4933-4ebf-87c3-233eb1e7df98
x-wasm-word-count: 218
x-wasm-outbound-links:
- https://webassembly.github.io/spec/js-api/
- https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/
x-wasm-backlinks:
- source: cloudflare/guest-capabilities.md
  id: c465ab14-f832-4652-b4db-d79f2a1da6d7
  line: 6
- source: cloudflare/index.md
  id: null
  line: 7
- source: wasm/design/abi-memory.md
  id: 29a172f0-5f7f-4078-9bcf-cd48b9b4a736
  line: 25
---

# Pass owned UTF-8 buffers between TypeScript and core Wasm in Workers

Use this path when TypeScript owns the request handler and the Rust guest exposes an explicit byte-buffer ABI. Build the Rust `cdylib` for `wasm32-unknown-unknown`, import its compiled module in the Worker, and instantiate it with the declared imports. The example guest is import-free. [^js] [^workers]

1. Allocate an input buffer and copy UTF-8 bytes into it. Pass the pointer and byte length together. Keep ownership of the input in the caller.
2. Call `transform(ptr, len, mode)`. A zero result represents a guest rejection. A nonzero result transfers a second allocation of the same length to the caller.
3. Read `guest.memory.buffer` again after the call and verify the range before opening a view. Decode with a fatal UTF-8 decoder. Release both owned allocations in `finally`, including when decoding fails. [^js]
4. Keep each request's offsets and instance scoped to that request. The fixture retains the input across a deliberate await to exercise overlapping lifetimes.

The example lives in `examples/worker-abi`. Run `python3 tools/worker_scenarios.py worker-abi .cache/receipts --install` from the skill root. It compares the result with a JavaScript reference, checks byte counts and forced memory growth, and checks the live allocation count after success and each failure. The overlap requests use different inputs and report whether both were pending in the same isolate.

See [ABI and memory lifecycle](../wasm/design/abi-memory.md) for general ownership decisions and [binary diagnosis](../guides/diagnose.md) for import and startup failures.

[^js]: [WebAssembly JavaScript interface](https://webassembly.github.io/spec/js-api/)
[^workers]: [Wasm in JavaScript Workers](https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/)
