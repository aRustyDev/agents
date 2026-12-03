---
type: Glossary
title: WebAssembly engineering glossary
description: Distinguish WebAssembly formats, loading phases, runtime contracts, and host capabilities across the
  skill’s workflows.
tags:
- glossary
- wasm
- abi
- wasi
- workers
status: stable
x-wasm-stage: refined
sources:
- resource: https://webassembly.github.io/spec/core/
  id: s1
  x-wasm-source-id: src-9a44ac5a4163d719
- resource: https://component-model.bytecodealliance.org/design/why-component-model.html
  id: s2
  x-wasm-source-id: src-3beb7393af399b37
- resource: https://webassembly.github.io/spec/js-api/
  id: s3
  x-wasm-source-id: src-a31e2c40cff8095c
- resource: https://nodejs.org/api/esm.html#wasm-modules
  id: s4
  x-wasm-source-id: src-5604e0fd32c46849
- resource: https://github.com/cloudflare/workers-rs/releases/tag/v0.9.0
  id: s5
  x-wasm-source-id: src-ebf1744026be228c
- resource: https://go.dev/wiki/WebAssembly
  id: s6
  x-wasm-source-id: src-a8bf6dd5d6da816a
- resource: https://wasm-bindgen.github.io/wasm-bindgen/reference/types.html
  id: s7
  x-wasm-source-id: src-8deb2112ec865db3
- resource: https://github.com/WebAssembly/component-model/blob/main/design/mvp/CanonicalABI.md
  id: s8
  x-wasm-source-id: src-92cade68fd01fedf
- resource: https://component-model.bytecodealliance.org/design/wit.html
  id: s9
  x-wasm-source-id: src-8cd0c3d65aff7d6c
- resource: https://github.com/WebAssembly/WASI
  id: s10
  x-wasm-source-id: src-1ba8d1a270eab295
- resource: https://docs.wasmtime.dev/cli-options.html
  id: s11
  x-wasm-source-id: src-e5a2af0d5a169740
- resource: https://tinygo.org/docs/reference/usage/important-options/
  id: s12
  x-wasm-source-id: src-ba706ff79462fe8d
- resource: https://developers.cloudflare.com/workers/runtime-apis/webassembly/
  id: s13
  x-wasm-source-id: src-c5ac42cbdf2cd365
- resource: https://developers.cloudflare.com/workers/reference/how-workers-works/
  id: s14
  x-wasm-source-id: src-a59a3164e5f546ac
- resource: https://developers.cloudflare.com/workers/local-development/
  id: s15
  x-wasm-source-id: src-27105f7f55548960
x-wasm-id: 09469505-22c4-4175-953c-259f269aa528
id: 09469505-22c4-4175-953c-259f269aa528
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T14:22:08+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
x-wasm-word-count: 683
x-wasm-outbound-links:
- https://webassembly.github.io/spec/core/
- https://component-model.bytecodealliance.org/design/why-component-model.html
- https://webassembly.github.io/spec/js-api/
- https://nodejs.org/api/esm.html#wasm-modules
- https://github.com/cloudflare/workers-rs/releases/tag/v0.9.0
- https://go.dev/wiki/WebAssembly
- https://wasm-bindgen.github.io/wasm-bindgen/reference/types.html
- https://github.com/WebAssembly/component-model/blob/main/design/mvp/CanonicalABI.md
- https://component-model.bytecodealliance.org/design/wit.html
- https://github.com/WebAssembly/WASI
- https://docs.wasmtime.dev/cli-options.html
- https://tinygo.org/docs/reference/usage/important-options/
- https://developers.cloudflare.com/workers/runtime-apis/webassembly/
- https://developers.cloudflare.com/workers/reference/how-workers-works/
- https://developers.cloudflare.com/workers/local-development/
x-wasm-backlinks:
- source: guides/index.md
  id: null
  line: 5
- source: refined/index.md
  id: null
  line: 6
verified:
- by: process:glossary-occurrence-check
  at: '2026-12-03T14:26:09+00:00'
---

# WebAssembly engineering glossary

Sense IDs are stable across wording and path changes. Each linked occurrence names a phrase used in that document. The glossary cites the relevant specification, host documentation, or release notes for each sense. Host tests remain scoped to their individual receipts.

| Term and sense ID | Definition | Corpus occurrences |
|---|---|---|
| Core module `core-module` | A typed unit in the core Wasm format that declares definitions, imports, and exports such as functions, tables, memories, and globals. The JS API represents compiled core code as a `WebAssembly.Module`. [^s1] [^s3] | [core module](../wasm/hosts.md), [core module](../wasm/refined/js-host-probes.md) |
| Component `component-binary` | A Component Model binary with richer typed interfaces. It can compose core modules and other components and use adapters at their boundaries. Its host needs a component loader or an explicit translation step. [^s2] | [component-capable host](../wasm/hosts.md), [component host](../wasm/design/host-boundaries.md) |
| WebAssembly text format `wat-core-text` | A readable notation for core Wasm. A textual core artifact can be assembled to a binary or printed from one. [^s1] | [WebAssembly text format (WAT)](../wasm/design/abi-memory.md) |
| Core import `core-external-import` | An external definition required by a core module. A host or previously linked instance supplies a matching entity at instantiation. A JavaScript import object keys entries by the binary’s module and field names. [^s1] [^s3] | [import namespace/name/kind/signature](../wasm/design/abi-memory.md), [application imports](../cloudflare/go-worker.md) |
| Core export `core-external-export` | A named definition that a core instance makes accessible to its host or other linked instances. JavaScript exposes those definitions on `instance.exports`. [^s1] [^s3] | [`instance.exports.add`](../cloudflare/go-worker.md), [scalar export](../wasm/toolchains.md) |
| Wasm instance `core-instance` | The runtime result of instantiating a core module with its imports. A module may be instantiated more than once, and imported memory or other state can be shared across instances by the embedder. [^s1] [^s3] | [yields an `Instance`](../wasm/design/abi-memory.md), [fresh instance per request](../cloudflare/tinygo-worker.md) |
| JavaScript source-phase import `esm-source-import` | An ESM Wasm import that yields a compiled `WebAssembly.Module` for a caller to instantiate. The documented syntax is `import source` in Node and the generated `workers-rs` 0.9.0 entrypoint. [^s4] [^s5] | [`import source`](../cloudflare/rust-worker.md), [`import source`](../wasm/hosts.md) |
| JavaScript instance-phase import `esm-instance-import` | An ESM Wasm import that exposes exports from a module after the loader instantiates it. Node 26.14.0 documents an experimental stability level for this loading phase. [^s4] | [instance-phase imports experimental](../wasm/hosts.md), [instance-phase import issued](../wasm/refined/js-host-probes.md) |
| JavaScript runtime glue `guest-js-glue` | JavaScript paired with a compiled artifact to satisfy host imports, drive runtime startup, or convert values across the guest boundary. The Go runtime shim and generated Rust bindings have their own version and initialization contracts. [^s6] [^s7] | [matching glue](../cloudflare/go-worker.md), [Generate ESM bindings](../cloudflare/rust-module-worker.md) |
| Linear memory `core-linear-memory` | Byte-addressed storage visible to Wasm through an indexed memory, with bounds checks and growth in pages. A JS view over a fixed-length buffer may need replacing after growth. [^s1] [^s3] | [current buffer before creating a view](../wasm/design/abi-memory.md), [prior memory view](../wasm/refined/js-host-probes.md) |
| Application binary interface `core-abi-contract` | The boundary contract for calls and data, including required imports, exported signatures, and conventions for representing and owning memory. [^s1] [^s3] | [ABI boundary](../wasm/toolchains.md), [artifact's ABI](../cloudflare/tinygo-worker.md) |
| Canonical ABI `component-canonical-abi` | The Component Model rules for lowering and lifting interface values between components and lower-level core representations, including conventions for values stored in linear memory. [^s8] | [Canonical ABI](../wasm/design/abi-memory.md) |
| WIT world `wit-world` | A WIT definition of the interfaces and functions a component imports and exports. A host uses the world to understand which capabilities it must provide. [^s9] | [WIT world](../wasm/hosts.md), [WIT world](../wasm/design/host-boundaries.md) |
| WASI Preview 1 `wasi-preview1` | The WASI system interface family exposed to core modules through imports conventionally named `wasi_snapshot_preview1`. A JavaScript shim can satisfy a subset of these imports for a specific guest. [^s10] [^s11] [^s12] | [WASI Preview 1](../wasm/hosts.md), [`wasi_snapshot_preview1.fd_write`](../cloudflare/tinygo-worker.md) |
| WASI 0.2 / Preview 2 `wasi-preview2` | The WASI 0.2 interface family specified in WIT for components, with versioned interfaces and worlds implemented by an appropriate host. [^s9] [^s10] | [WASI 0.2 / Preview 2](../wasm/hosts.md) |
| WASI command `wasi-command-entry` | A program started by a host to run an entrypoint. Wasmtime’s documented defaults include `_start` for core command modules and `wasi:cli/run` for command components. [^s11] | [a command normally enters](../wasm/hosts.md), [default command build](../cloudflare/tinygo-worker.md) |
| Core reactor `core-reactor-init` | A library-style instance that initializes runtime state and exposes functions for later calls. TinyGo’s `c-shared` build mode exposes `_initialize` for this role. [^s12] | [reactor mode provides](../cloudflare/tinygo-worker.md), [initialize(instance)](../wasm/hosts.md) |
| SIMD `core-fixed-width-simd` | Vector instructions that operate on multiple lanes of a value. Core Wasm SIMD uses `v128`, and Cloudflare documents SIMD support in Workers. [^s1] [^s13] | [documents SIMD](../wasm/design/host-boundaries.md) |
| Workers isolate `workers-isolate` | A Workers execution environment that can handle multiple requests over a single-threaded event loop. Scope request-specific state to the request and check the lifecycle of isolate-level caches. [^s14] | [Initialize once per isolate](../wasm/design/abi-memory.md) |
| workerd `workers-local-runtime` | The open-source runtime used for local Worker execution. A local result is tied to the actual workerd version and app compatibility settings. [^s15] | [Local workerd](../cloudflare/rust-module-worker.md), [local workerd](../cloudflare/rust-worker.md) |

[^s1]: [WebAssembly Core Specification 3.0](https://webassembly.github.io/spec/core/)
[^s2]: [Component Model overview](https://component-model.bytecodealliance.org/design/why-component-model.html)
[^s3]: [WebAssembly JavaScript interface](https://webassembly.github.io/spec/js-api/)
[^s4]: [Node.js 26.14.0 Wasm ESM documentation](https://nodejs.org/api/esm.html#wasm-modules)
[^s5]: [workers-rs 0.9.0 release](https://github.com/cloudflare/workers-rs/releases/tag/v0.9.0)
[^s6]: [Go WebAssembly wiki](https://go.dev/wiki/WebAssembly)
[^s7]: [wasm-bindgen supported interop types](https://wasm-bindgen.github.io/wasm-bindgen/reference/types.html)
[^s8]: [Component Model Canonical ABI](https://github.com/WebAssembly/component-model/blob/main/design/mvp/CanonicalABI.md)
[^s9]: [WIT reference](https://component-model.bytecodealliance.org/design/wit.html)
[^s10]: [WASI project and preview versions](https://github.com/WebAssembly/WASI)
[^s11]: [Wasmtime CLI command and component invocation](https://docs.wasmtime.dev/cli-options.html)
[^s12]: [TinyGo build modes](https://tinygo.org/docs/reference/usage/important-options/)
[^s13]: [Cloudflare Wasm runtime and supported proposals](https://developers.cloudflare.com/workers/runtime-apis/webassembly/)
[^s14]: [Cloudflare Workers isolate and concurrency model](https://developers.cloudflare.com/workers/reference/how-workers-works/)
[^s15]: [Cloudflare Workers local development](https://developers.cloudflare.com/workers/local-development/)
