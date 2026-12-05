---
type: Workflow
title: Call a standard Go Wasm export from a TypeScript Worker
description: Compile for js/wasm, bundle the Go JavaScript host glue, and call a Wasm export while the Go runtime
  is active.
tags:
- cloudflare-workers
- go
- wasm
- javascript-interop
status: stable
x-wasm-stage: distilled
sources:
- resource: https://go.dev/wiki/WebAssembly
  id: s1
  x-wasm-source-id: src-a8bf6dd5d6da816a
- resource: https://go.dev/doc/go1.24
  id: s2
  x-wasm-source-id: src-de27b5b1b2de67dc
- resource: https://github.com/golang/go/blob/go1.27.4/lib/wasm/wasm_exec.js
  id: s3
  x-wasm-source-id: src-afd5afae1a3dc753
- resource: https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/
  id: s4
  x-wasm-source-id: src-de2079a550dd332f
- resource: https://developers.cloudflare.com/workers/wrangler/bundling/
  id: s5
  x-wasm-source-id: src-9c14decb7a2890e6
x-wasm-id: 02fb0427-6e2e-472f-b76e-562aee9888fd
id: 02fb0427-6e2e-472f-b76e-562aee9888fd
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T14:22:08+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
x-wasm-word-count: 200
x-wasm-outbound-links:
- https://go.dev/wiki/WebAssembly
- https://go.dev/doc/go1.24
- https://github.com/golang/go/blob/go1.27.4/lib/wasm/wasm_exec.js
- https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/
- https://developers.cloudflare.com/workers/wrangler/bundling/
x-wasm-backlinks:
- source: cloudflare/index.md
  id: null
  line: 3
- source: cloudflare/tinygo-worker.md
  id: 2d175770-cb1b-45b1-8b8a-6cdc5f72d133
  line: 12
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 11
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 12
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 16
- source: refined/workers-evidence.md
  id: 41e21bac-990f-4fba-9dd9-7fdf72c15b9f
  line: 6
verified:
- by: process:local-workerd-go-smoke
  at: '2026-12-03T14:26:09+00:00'
---

# Call a standard Go Wasm export from a TypeScript Worker

Use this workflow for Go code that can compile with `GOOS=js GOARCH=wasm` and run with JavaScript host imports. The local fixture uses Go 1.27.4, Wrangler 4.170.0, workerd 1.20261129.1, and Workers compatibility date `2026-12-01`. Go added `//go:wasmexport` in 1.24. The Go WASI Preview 1 reactor uses a separate target and host contract. [^s1] [^s2]

1. Build with `GOOS=js GOARCH=wasm go build -trimpath -o build/main.wasm ./main.go`. Copy `$(go env GOROOT)/lib/wasm/wasm_exec.js` from the compiler used for the build. The matching glue supplies the `gojs` imports and manages the Go runtime. [^s1] [^s3]
2. Import `main.wasm` from Worker TypeScript and instantiate the `WebAssembly.Module` with `go.importObject` and any application imports. This path uses a Wrangler-bundled Wasm module. [^s4] [^s5]
3. Start with `go.run(instance)`. In the fixture, Go's `main` calls a synchronous host import, `fixture.invoke`, which calls `instance.exports.add` while the Go runtime is initialized. The request awaits `go.run` and returns the result after `main` exits. Keep each fixture instance and its state request-scoped. [^s3]

Run `npm ci`, `npm run build`, and `npm run dev` in `examples/go/`. `GET /` returns `200` with `42`. The local test also asserts repeated and concurrent responses. Its receipt records the complete import and export inventory.

If instantiation fails, compare `WebAssembly.Module.imports(module)` to the supplied import object. An absent `gojs` namespace points to missing or mismatched Go glue. A missing `fixture.invoke` points to the application import. Check initialization and exit order when a function exists in `instance.exports` but the call traps. For TinyGo, use its [separate compiler and runtime setup](tinygo-worker.md).

[^s1]: [Go WebAssembly wiki](https://go.dev/wiki/WebAssembly)
[^s2]: [Go 1.24 release notes](https://go.dev/doc/go1.24)
[^s3]: [Go 1.27.4 JavaScript runtime glue](https://github.com/golang/go/blob/go1.27.4/lib/wasm/wasm_exec.js)
[^s4]: [Wasm in JavaScript Workers](https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/)
[^s5]: [Wrangler bundling](https://developers.cloudflare.com/workers/wrangler/bundling/)
