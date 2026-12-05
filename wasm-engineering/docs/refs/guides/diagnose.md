---
type: Workflow
title: Diagnose Wasm binaries, imports, and host mismatches
description: Validate the bundled artifact, identify required imports, and reproduce the failure under the intended
  host.
tags:
- wasm
- validation
- imports
- exports
- wasi
- debugging
status: stable
x-wasm-stage: distilled
sources:
- resource: https://github.com/bytecodealliance/wasm-tools
  id: s1
  x-wasm-source-id: src-f1a1d8754ad77a16
- resource: https://webassembly.github.io/spec/js-api/
  id: s2
  x-wasm-source-id: src-a31e2c40cff8095c
- resource: https://nodejs.org/api/wasi.html
  id: s3
  x-wasm-source-id: src-c9c3219273e8a769
- resource: https://developers.cloudflare.com/workers/runtime-apis/webassembly/
  id: s4
  x-wasm-source-id: src-c5ac42cbdf2cd365
- resource: https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/
  id: s5
  x-wasm-source-id: src-de2079a550dd332f
x-wasm-id: 0e6afa9f-f3b0-4d43-8718-8ca14361b27b
id: 0e6afa9f-f3b0-4d43-8718-8ca14361b27b
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T14:22:08+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
x-wasm-word-count: 308
x-wasm-outbound-links:
- https://github.com/bytecodealliance/wasm-tools
- https://webassembly.github.io/spec/js-api/
- https://nodejs.org/api/wasi.html
- https://developers.cloudflare.com/workers/runtime-apis/webassembly/
- https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/
x-wasm-backlinks:
- source: cloudflare/worker-abi.md
  id: d2574835-4933-4ebf-87c3-233eb1e7df98
  line: 13
- source: guides/index.md
  id: null
  line: 3
- source: refined/format-evidence.md
  id: ba3d2ec7-d9b3-4d2d-8bfe-d2e0de697d60
  line: 6
verified:
- by: process:node-wasm-tools-diagnostics
  at: '2026-12-03T14:26:09+00:00'
---

# Diagnose Wasm binaries, imports, and host mismatches

Record the host and version, compiler or assembler and target, glue version, and actual artifact path. In a Worker, inspect the binary that Wrangler packages and record the Wrangler/workerd versions plus compatibility date and flags. Cloudflare documents statically importing a precompiled `.wasm` module for Workers, then supplying the imports at instantiation.[^s4][^s5]

## Validate bytes and identify the artifact

```sh
wasm-tools validate path/to/module.wasm
wasm-tools print path/to/module.wasm
```

Use the validator's byte offset to investigate corruption or unsupported features. Compare the validator feature settings to the intended host. A component has a different interface from a core module. Use `wasm-tools component wit` to inspect the component's WIT interface and choose a host that supports that artifact. See [host and format selection](../wasm/hosts.md).[^s1]

## Check link and startup requirements

For a compiled core `WebAssembly.Module`, use `WebAssembly.Module.imports(module)` and `.exports(module)` to inspect names and kinds. Read the WAT for type signatures and match the actual imports object on namespace, name, kind, and type. When generated glue provides the imports, inspect the glue and Wasm from the same build. If validation and linking pass, inspect initialization and the operation that traps. Check runtime lifecycle and [memory ownership](../wasm/design/abi-memory.md) before adding shims.[^s1][^s2]

An import in `wasi_snapshot_preview1` identifies a WASI Preview 1 interface requirement. Inspect `_start` or `_initialize` to determine the guest startup contract. Node.js 26.14.0 supplies Preview 1 imports through `node:wasi` and uses `wasi.start(instance)` for a command. For a Worker, verify that the intended runtime integration supplies each required import, or choose a compiler target and adapter suited to that runtime.[^s3][^s5]

## Reproduce and distinguish the failures

Run `node examples/diagnose/run.mjs` with `wasm-tools` 1.264.0 on `PATH`. On macOS arm64 with Node.js 26.14.0, the fixture identified the missing `fixture.increment` callable by name and returned `42` when supplied. A separate Preview 1 command linked and started with Node's WASI imports. A truncated type section failed validation at offset `0xa` and threw `CompileError` in Node. These results come from local Node.js. For a Worker smoke test, follow the [Rust module workflow](../cloudflare/rust-module-worker.md) or the entry for your compiler.

[^s1]: [Bytecode Alliance wasm-tools](https://github.com/bytecodealliance/wasm-tools)
[^s2]: [WebAssembly JavaScript Interface](https://webassembly.github.io/spec/js-api/)
[^s3]: [Node.js WASI](https://nodejs.org/api/wasi.html)
[^s4]: [Cloudflare Workers WebAssembly runtime](https://developers.cloudflare.com/workers/runtime-apis/webassembly/)
[^s5]: [Cloudflare Workers Wasm in JavaScript](https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/)
