---
type: Decision Guide
title: Choose a host for a WebAssembly artifact
description: Route core modules, WASI programs, and components to a compatible JavaScript or standalone runtime.
tags:
- hosts
- browser
- nodejs
- deno
- bun
- wasi
- components
status: stable
x-wasm-stage: distilled
sources:
- resource: https://webassembly.github.io/spec/js-api/
  id: s1
  x-wasm-source-id: src-a31e2c40cff8095c
- resource: https://developer.mozilla.org/en-US/docs/WebAssembly/Guides/Loading_and_running
  id: s2
  x-wasm-source-id: src-fe00ea032214265c
- resource: https://nodejs.org/api/esm.html#wasm-modules
  id: s3
  x-wasm-source-id: src-5604e0fd32c46849
- resource: https://docs.deno.com/runtime/reference/wasm/#wasm-modules
  id: s4
  x-wasm-source-id: src-6b9cd962aef66d87
- resource: https://bun.sh/docs/bundler/loaders
  id: s5
  x-wasm-source-id: src-e25bd85c0bd9b53d
- resource: https://github.com/WebAssembly/WASI
  id: s6
  x-wasm-source-id: src-1ba8d1a270eab295
- resource: https://blog.rust-lang.org/2024/04/09/updates-to-rusts-wasi-targets/
  id: s7
  x-wasm-source-id: src-3d4dd2ba7fd5b14c
- resource: https://blog.rust-lang.org/2024/11/26/wasip2-tier-2/
  id: s8
  x-wasm-source-id: src-ede8bc1cbf6bd7bb
- resource: https://docs.wasmtime.dev/cli-options.html
  id: s9
  x-wasm-source-id: src-e5a2af0d5a169740
- resource: https://nodejs.org/docs/latest-v24.x/api/wasi.html
  id: s10
  x-wasm-source-id: src-36c1f42552c03499
- resource: https://developers.cloudflare.com/workers/runtime-apis/webassembly/
  id: s11
  x-wasm-source-id: src-c5ac42cbdf2cd365
- resource: https://component-model.bytecodealliance.org/design/wit.html
  id: s12
  x-wasm-source-id: src-8cd0c3d65aff7d6c
- resource: https://github.com/bytecodealliance/jco
  id: s13
  x-wasm-source-id: src-048421381c2cef9e
x-wasm-id: 24a30603-c474-4586-a010-d3c6f5e6b610
id: 24a30603-c474-4586-a010-d3c6f5e6b610
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T15:50:19+00:00'
x-wasm-review-state: approved
x-wasm-needs:
- verification
x-wasm-word-count: 534
x-wasm-outbound-links:
- https://webassembly.github.io/spec/js-api/
- https://developer.mozilla.org/en-US/docs/WebAssembly/Guides/Loading_and_running
- https://nodejs.org/api/esm.html#wasm-modules
- https://docs.deno.com/runtime/reference/wasm/#wasm-modules
- https://bun.sh/docs/bundler/loaders
- https://github.com/WebAssembly/WASI
- https://blog.rust-lang.org/2024/04/09/updates-to-rusts-wasi-targets/
- https://blog.rust-lang.org/2024/11/26/wasip2-tier-2/
- https://docs.wasmtime.dev/cli-options.html
- https://nodejs.org/docs/latest-v24.x/api/wasi.html
- https://developers.cloudflare.com/workers/runtime-apis/webassembly/
- https://component-model.bytecodealliance.org/design/wit.html
- https://github.com/bytecodealliance/jco
x-wasm-backlinks:
- source: guides/diagnose.md
  id: 0e6afa9f-f3b0-4d43-8718-8ca14361b27b
  line: 13
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 8
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 9
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 14
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 15
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 20
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 21
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 22
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 23
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 24
- source: refined/format-evidence.md
  id: ba3d2ec7-d9b3-4d2d-8bfe-d2e0de697d60
  line: 6
- source: wasm/design/abi-memory.md
  id: 29a172f0-5f7f-4078-9bcf-cd48b9b4a736
  line: 23
- source: wasm/design/host-boundaries.md
  id: e926d638-14c4-4da0-9ffe-4ccebe0a5d58
  line: 12
- source: wasm/index.md
  id: null
  line: 3
- source: wasm/refined/js-host-probes.md
  id: 4eb1191f-7924-4b96-afa3-081c97649cfa
  line: 55
- source: wasm/toolchains.md
  id: 50073bc8-8aba-4ffc-b336-9adddbc9aee0
  line: 14
- source: wasm/wasmtime-preview1.md
  id: b8724806-67a3-4373-895f-52df15989001
  line: 6
---

# Choose a host for a WebAssembly artifact

Identify the artifact before choosing the loader. A `.wasm` extension can describe a core module or a component. `wasm-tools print artifact.wasm` exposes `(module` or `(component` at the top level. Inspect imports and look for JS glue, WASI namespaces, or a WIT world. Check the resulting interface against the exact host version and flags. [ABI and memory ownership](design/abi-memory.md)

## JavaScript hosts

| Host | Documented route | Smoke check |
|---|---|---|
| Browser | For a fetched core module, pass `fetch(url)` to `WebAssembly.instantiateStreaming` with its imports and serve `application/wasm`. `WebAssembly.instantiate` also accepts buffered bytes. For a threaded build, check the browser’s cross-origin isolation and shared-memory prerequisites. [^s1][^s2] | Record the browser build and compiler version. Check the network response and invoke one known export in the target browser. |
| Node.js | File bytes plus the standard JS API give an explicit loader. Node 24.5.0 and 22.19.0 removed the flag requirement for Wasm module imports on their release lines. Node 24.0.0 added `import source`, which yields a compiled module for custom instantiation. Node 26.14.0 still labels instance-phase imports experimental. [^s1][^s3] | Check the exact Node version, package module mode, import shape, and whether startup emits an experimental warning. |
| Deno | Deno 2.1 introduced typed core Wasm module imports. Standard JS API instantiation is also available. [^s4] | Run `deno check` and `deno run` with the locked module graph and check the returned export. |
| Bun | Bun 1.4.5 loader documentation lists `.wasm` and documents loader selection. Treat the runtime loader and the emitted bundle as distinct artifacts. [^s5] | Pin Bun and inspect the value imported before and after bundling, then invoke a known export with actual imports. |
| Cloudflare Workers | Cloudflare documents instantiation of precompiled modules. Use the Workers-specific import and glue configuration. [^s11] | Use a pinned local Wrangler/workerd run with the project’s compatibility date and flags. See [Rust modules in a Worker](../cloudflare/rust-module-worker.md). |

The [local JS host probe](refined/js-host-probes.md) records the observed Node 26.14.0 and Deno 2.9.8 results for one import-free core module.
The [Chromium and Bun smoke tests](browser-bun.md) exercise an explicit host import, browser streaming and shared-memory fallback, and Bun loading before and after bundling.

## WASI and components

- **WASI Preview 1** uses core modules with `wasi_snapshot_preview1` imports. Rust 1.78 introduced `wasm32-wasip1` as the renamed target. In Wasmtime, a command normally enters `_start`. In Node 24.23.0, use `WASI` with `version: 'preview1'`, provide `getImportObject()`, and call `start(instance)` for a command or `initialize(instance)` for a reactor. Node documents trust limitations for its WASI implementation. [^s6][^s7][^s9][^s10]
- **WASI 0.2 / Preview 2** defines WIT interfaces for components. Rust 1.82 established tier 2 support for `wasm32-wasip2`. Wasmtime’s CLI runs `wasi:cli/run` on command components. The upstream WASI repository also tracks 0.3 as Preview 3. Record the exact WASI interface package versions and host implementations across these revisions. [^s6][^s8][^s9]
- **WIT and component bindings** describe imports and exports as a world. Run `wasm-tools component wit artifact.wasm` to inspect the world. Select a component-capable host or use a pinned `jco` transpilation that emits JavaScript and core Wasm, then test the emitted shims on that JavaScript host. Track which host implements every imported interface. [^s1][^s9][^s12][^s13]
- **Workers WASI** is documented as experimental with partial syscall coverage. Treat the adapter release and its implemented imports as the evidence boundary. Use the published Worker core-module route when the artifact only needs computation. [^s11]

For a standalone smoke check, pin `wasmtime --version`, inspect the binary, and run `wasmtime run ./program.wasm` with a fixture input. Record exit code, output, and any preopened directories. Grant only the host capabilities exercised by the fixture. See [host boundaries](design/host-boundaries.md).

Run [Preview 1 command verification](wasmtime-preview1.md) for a core artifact. For a typed guest interface, see [WIT composition in Wasmtime and Node](component-compose.md).

[^s1]: [WebAssembly JavaScript interface, 2026-12-03 editor’s draft](https://webassembly.github.io/spec/js-api/)
[^s2]: [MDN browser loading guide](https://developer.mozilla.org/en-US/docs/WebAssembly/Guides/Loading_and_running)
[^s3]: [Node.js 26.14.0 Wasm ESM documentation](https://nodejs.org/api/esm.html#wasm-modules)
[^s4]: [Deno Wasm modules](https://docs.deno.com/runtime/reference/wasm/#wasm-modules)
[^s5]: [Bun 1.4.5 loader documentation](https://bun.sh/docs/bundler/loaders)
[^s6]: [WASI project and preview versions](https://github.com/WebAssembly/WASI)
[^s7]: [Rust WASI target naming and removal schedule](https://blog.rust-lang.org/2024/04/09/updates-to-rusts-wasi-targets/)
[^s8]: [Rust 1.82 WASI Preview 2 support](https://blog.rust-lang.org/2024/11/26/wasip2-tier-2/)
[^s9]: [Wasmtime CLI command and component invocation](https://docs.wasmtime.dev/cli-options.html)
[^s10]: [Node 24.23.0 WASI API and security scope](https://nodejs.org/docs/latest-v24.x/api/wasi.html)
[^s11]: [Cloudflare Workers Wasm and WASI support, updated 2026-04-23](https://developers.cloudflare.com/workers/runtime-apis/webassembly/)
[^s12]: [WIT reference](https://component-model.bytecodealliance.org/design/wit.html)
[^s13]: [Bytecode Alliance Jco](https://github.com/bytecodealliance/jco)
