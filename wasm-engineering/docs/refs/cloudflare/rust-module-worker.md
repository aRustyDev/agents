---
type: Workflow
title: Call Rust Wasm from a TypeScript Worker
description: Build a Rust core module, bundle it separately from the generated ESM glue, and verify an export in
  local workerd.
tags:
- rust
- workers
- wasm-bindgen
- typescript
- bundling
status: stable
x-wasm-stage: distilled
sources:
- resource: https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/
  id: s1
  x-wasm-source-id: src-de2079a550dd332f
- resource: https://wasm-bindgen.github.io/wasm-bindgen/reference/deployment.html
  id: s2
  x-wasm-source-id: src-ef3b74656011c1fa
- resource: https://developers.cloudflare.com/workers/wrangler/bundling/
  id: s3
  x-wasm-source-id: src-9c14decb7a2890e6
- resource: https://doc.rust-lang.org/rustc/platform-support/wasm32-unknown-unknown.html
  id: s4
  x-wasm-source-id: src-45a9e88b37633436
x-wasm-id: 558cbe7b-37cf-427e-a1a3-fe3726ee424f
id: 558cbe7b-37cf-427e-a1a3-fe3726ee424f
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T14:22:08+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
x-wasm-word-count: 215
x-wasm-outbound-links:
- https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/
- https://wasm-bindgen.github.io/wasm-bindgen/reference/deployment.html
- https://developers.cloudflare.com/workers/wrangler/bundling/
- https://doc.rust-lang.org/rustc/platform-support/wasm32-unknown-unknown.html
x-wasm-backlinks:
- source: cloudflare/compatibility-upgrades.md
  id: 03585061-c439-4be3-9d5f-732d60b89a98
  line: 4
- source: cloudflare/index.md
  id: null
  line: 5
- source: cloudflare/rust-worker.md
  id: 2d96e21f-3eeb-4669-88da-fe0ef9f2ade2
  line: 4
- source: guides/diagnose.md
  id: 0e6afa9f-f3b0-4d43-8718-8ca14361b27b
  line: 23
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 16
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 27
- source: refined/workers-evidence.md
  id: 41e21bac-990f-4fba-9dd9-7fdf72c15b9f
  line: 6
- source: wasm/design/abi-memory.md
  id: 29a172f0-5f7f-4078-9bcf-cd48b9b4a736
  line: 15
- source: wasm/hosts.md
  id: 24a30603-c474-4586-a010-d3c6f5e6b610
  line: 14
- source: wasm/toolchains.md
  id: 50073bc8-8aba-4ffc-b336-9adddbc9aee0
  line: 14
verified:
- by: process:local-workerd-rust-module-smoke
  at: '2026-12-03T14:26:09+00:00'
---

# Call Rust Wasm from a TypeScript Worker

Use this workflow when TypeScript owns request handling and Rust supplies a compute module. If Rust owns the fetch handler, use the [complete Rust Worker workflow](rust-worker.md).

## Build and integrate

Set the crate type to `cdylib`, compile for `wasm32-unknown-unknown`, and mark exported Rust functions with `#[wasm_bindgen]`. Check dependencies for host assumptions because the Rust target supplies a minimal environment.[^s4]

Generate ESM bindings with the same version of the `wasm-bindgen` CLI and crate. Use `--target web` to generate an initializer you can call explicitly. Statically import the companion `.wasm` file and pass the imported `WebAssembly.Module` to `init({ module_or_path: module })`. This uses the generated import object and starts the module without fetching the browser-style default URL.[^s1][^s2]

```typescript
import init, { add } from "../generated/arithmetic.js";
import module from "../generated/arithmetic_bg.wasm";

await init({ module_or_path: module });
```

The verified fixture lives in `examples/rust-module`. Build it with `npm run build`, inspect the separate Wasm artifact and its import with `npm exec -- wrangler deploy --dry-run --outdir dist`, then run `npm run dev` and request `/`. For a link error, inspect the exact binary that Wrangler bundles, compare the Wasm imports to the generated glue, and rebuild the two together. Wrangler handles `.wasm` as a separate module in the default bundling configuration.[^s1][^s3]

## Verification scope

Local workerd on macOS arm64 returned HTTP `200` and body `42` on three requests. The build used Rust 1.100.1, `wasm32-unknown-unknown`, `wasm-bindgen` 0.2.130, Wrangler 4.170.0, and workerd package 1.20261129.1 at compatibility date `2026-12-01` with no explicit flags. The observed binary exports `add` and imports a generated externref table initializer. Cloudflare documents the Wasm module import behavior for hosted Workers.[^s1]

[^s1]: [Cloudflare Workers — Wasm in JavaScript](https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/)
[^s2]: [wasm-bindgen guide — Deploying Rust and WebAssembly](https://wasm-bindgen.github.io/wasm-bindgen/reference/deployment.html)
[^s3]: [Wrangler bundling](https://developers.cloudflare.com/workers/wrangler/bundling/)
[^s4]: [The rustc book — wasm32-unknown-unknown](https://doc.rust-lang.org/rustc/platform-support/wasm32-unknown-unknown.html)
