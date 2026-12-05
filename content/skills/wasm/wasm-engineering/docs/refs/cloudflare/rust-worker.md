---
type: Workflow
title: Build and debug a complete Rust Worker
description: Build a Rust fetch handler with workers-rs and diagnose a missing generated entrypoint in Wrangler.
tags:
- rust
- workers
- workers-rs
- worker-build
- debugging
status: stable
x-wasm-stage: distilled
sources:
- resource: https://developers.cloudflare.com/workers/languages/rust/
  id: s1
  x-wasm-source-id: src-5f5d08351311a5e3
- resource: https://github.com/cloudflare/workers-rs/releases/tag/v0.9.0
  id: s2
  x-wasm-source-id: src-ebf1744026be228c
- resource: https://developers.cloudflare.com/workers/wrangler/bundling/
  id: s3
  x-wasm-source-id: src-9c14decb7a2890e6
- resource: https://github.com/cloudflare/workers-rs/blob/v0.9.0/worker-build/README.md
  id: s4
  x-wasm-source-id: src-84cacbd3c4851a32
x-wasm-id: 2d96e21f-3eeb-4669-88da-fe0ef9f2ade2
id: 2d96e21f-3eeb-4669-88da-fe0ef9f2ade2
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T14:22:08+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
x-wasm-word-count: 244
x-wasm-outbound-links:
- https://developers.cloudflare.com/workers/languages/rust/
- https://github.com/cloudflare/workers-rs/releases/tag/v0.9.0
- https://developers.cloudflare.com/workers/wrangler/bundling/
- https://github.com/cloudflare/workers-rs/blob/v0.9.0/worker-build/README.md
x-wasm-backlinks:
- source: cloudflare/compatibility-upgrades.md
  id: 03585061-c439-4be3-9d5f-732d60b89a98
  line: 4
- source: cloudflare/index.md
  id: null
  line: 6
- source: cloudflare/rust-module-worker.md
  id: 558cbe7b-37cf-427e-a1a3-fe3726ee424f
  line: 4
- source: cloudflare/rust-worker-d1.md
  id: 719a5a2e-c1c6-4181-a43f-2d898da74916
  line: 4
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 14
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 27
- source: refined/workers-evidence.md
  id: 41e21bac-990f-4fba-9dd9-7fdf72c15b9f
  line: 6
verified:
- by: process:local-workerd-rust-worker-smoke
  at: '2026-12-03T14:26:09+00:00'
---

# Build and debug a complete Rust Worker

Choose `workers-rs` when Rust implements the Worker event handler and uses Cloudflare’s Worker bindings. If JavaScript or TypeScript handles requests and only calls Rust for computation, use the [Rust module workflow](rust-module-worker.md).[^s1]

## Build and serve the generated entrypoint

Use a `cdylib` crate with a `#[event(fetch)]` handler and the `wasm32-unknown-unknown` target. Configure Wrangler’s custom build to invoke `worker-build` and set `main` to the generated `build/index.js`. The Wasm export and the JavaScript adapter are coupled build outputs. In `workers-rs` 0.9.0, the generated entrypoint uses the Wasm source-phase import, so the Wrangler build and runtime must support that syntax.[^s1][^s2][^s3]

The verified fixture lives in `examples/rust-worker`. Use `worker-build` 0.9.0 and `wasm-bindgen-cli` 0.2.130 with the corresponding Cargo lockfile. Set `WASM_BINDGEN_BIN` to the matching CLI when supplying it explicitly. Run `npm run build`, then `npm run dev` and request `/`. The example disables the optional optimization step with `--no-opt`.[^s4]

For a Rust handler that needs durable record storage, follow [local D1 persistence](rust-worker-d1.md).

## Diagnose a missing entrypoint

When Wrangler says `build/index.js` was not found, check the custom build exit status and its working directory. Check that `build/index.js` and `build/index_bg.wasm` appear, then compare Wrangler's `main` to the actual output path. If `worker-build` succeeds but bundling fails near `import source`, inspect the generated entrypoint and Wrangler version before changing the Rust target.[^s2][^s3]

## Verification scope

On macOS arm64, a dry run against a disposable config without its build hook failed with exit code `1` and the missing `build/index.js` message. The original config built successfully and local workerd returned HTTP `200` and body `42` on three requests. The test used Rust 1.100.1, `wasm32-unknown-unknown`, `worker` and `worker-build` 0.9.0, `wasm-bindgen` 0.2.130, Wrangler 4.170.0, and workerd package 1.20261129.1 at compatibility date `2026-12-01` with no explicit flags.

[^s1]: [Cloudflare Rust Workers](https://developers.cloudflare.com/workers/languages/rust/)
[^s2]: [workers-rs 0.9.0 release](https://github.com/cloudflare/workers-rs/releases/tag/v0.9.0)
[^s3]: [Wrangler bundling](https://developers.cloudflare.com/workers/wrangler/bundling/)
[^s4]: [worker-build 0.9.0 reference](https://github.com/cloudflare/workers-rs/blob/v0.9.0/worker-build/README.md)
