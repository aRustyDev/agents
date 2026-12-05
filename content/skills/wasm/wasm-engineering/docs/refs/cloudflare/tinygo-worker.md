---
type: Workflow
title: Call a TinyGo Wasm reactor from a TypeScript Worker
description: Build and initialize a TinyGo reactor with matching JavaScript glue before calling its Wasm export.
tags:
- cloudflare-workers
- tinygo
- reactor
- wasm
- javascript-interop
status: stable
x-wasm-stage: distilled
sources:
- resource: https://tinygo.org/docs/guides/webassembly/wasm/
  id: s1
  x-wasm-source-id: src-5228e95d36a19661
- resource: https://tinygo.org/docs/reference/usage/important-options/
  id: s2
  x-wasm-source-id: src-ba706ff79462fe8d
- resource: https://github.com/tinygo-org/tinygo/releases/tag/v0.45.0
  id: s3
  x-wasm-source-id: src-0a21c9c08ca7a2be
- resource: https://developers.cloudflare.com/workers/wrangler/bundling/
  id: s4
  x-wasm-source-id: src-9c14decb7a2890e6
- resource: https://github.com/WebAssembly/binaryen/releases/tag/version_133
  id: s5
  x-wasm-source-id: src-4f2e96b988d9c4e9
x-wasm-id: 2d175770-cb1b-45b1-8b8a-6cdc5f72d133
id: 2d175770-cb1b-45b1-8b8a-6cdc5f72d133
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T14:22:08+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
x-wasm-word-count: 199
x-wasm-outbound-links:
- https://tinygo.org/docs/guides/webassembly/wasm/
- https://tinygo.org/docs/reference/usage/important-options/
- https://github.com/tinygo-org/tinygo/releases/tag/v0.45.0
- https://developers.cloudflare.com/workers/wrangler/bundling/
- https://github.com/WebAssembly/binaryen/releases/tag/version_133
x-wasm-backlinks:
- source: cloudflare/go-worker.md
  id: 02fb0427-6e2e-472f-b76e-562aee9888fd
  line: 12
- source: cloudflare/index.md
  id: null
  line: 4
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 13
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 18
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 21
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 23
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 24
- source: refined/workers-evidence.md
  id: 41e21bac-990f-4fba-9dd9-7fdf72c15b9f
  line: 6
verified:
- by: process:local-workerd-tinygo-smoke
  at: '2026-12-03T14:26:09+00:00'
---

# Call a TinyGo Wasm reactor from a TypeScript Worker

Use this workflow for a TinyGo library called by a JavaScript Worker. The fixture uses TinyGo 0.45.0 with Go 1.27.4, LLVM 22.1.4, Binaryen 133, Wrangler 4.170.0, workerd 1.20261129.1, and compatibility date `2026-12-01`. [^s3] [^s5]

1. Export a typed function with `//go:wasmexport`. Build with `tinygo build -target=wasm -buildmode=c-shared -o build/main.wasm ./main.go`. For this target the default mode is a command. The explicit reactor mode provides `_initialize` and supports calls after initialization. [^s1] [^s2]
2. Copy `$(tinygo env TINYGOROOT)/targets/wasm_exec.js` from the exact TinyGo build. Import the `.wasm` in the Worker and instantiate the compiled module with that shim's `importObject`. In the tested artifact, the shim supplies `gojs.runtime.sleepTicks`, `wasi_snapshot_preview1.fd_write`, and `wasi_snapshot_preview1.random_get`. These imports describe the artifact's ABI and are satisfied by the JavaScript shim in this Worker. [^s1] [^s4]
3. Await `go.run(instance)` to initialize the reactor, then call `instance.exports.add`. The fixture creates a fresh instance per request. [^s1] [^s2]

Run `npm ci`, `npm run build`, and `npm run dev` in `examples/tinygo/`. `GET /` returns `200` with `42`. The receipt records commands, imports, exports, and sequential and concurrent responses. During verification, the default command build exited through `_start`, and the subsequent export call trapped in Node.js 26.14.0. The reactor build initialized and returned `42` under local workerd. If TinyGo cannot find `wasm-opt`, install Binaryen and put it on `PATH` or set `WASMOPT` to the pinned executable. [^s2] [^s5]

Use the [standard Go workflow](go-worker.md) when the project builds with `go` directly. Check the toolchain and the actual imports before substituting a host shim. [^s1]

[^s1]: [TinyGo JavaScript Wasm guide](https://tinygo.org/docs/guides/webassembly/wasm/)
[^s2]: [TinyGo build modes](https://tinygo.org/docs/reference/usage/important-options/)
[^s3]: [TinyGo 0.45.0 release](https://github.com/tinygo-org/tinygo/releases/tag/v0.45.0)
[^s4]: [Wrangler bundling](https://developers.cloudflare.com/workers/wrangler/bundling/)
[^s5]: [Binaryen 133 release](https://github.com/WebAssembly/binaryen/releases/tag/version_133)
