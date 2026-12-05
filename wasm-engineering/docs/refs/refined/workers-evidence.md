---
type: Evidence Synthesis
title: Workers integration evidence
description: Reconcile core-module loading and generated glue across Go, TinyGo, and Rust Workers.
tags:
- workers
- interoperability
- provenance
status: stable
x-wasm-stage: refined
sources:
- resource: https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/
  id: host
  x-wasm-source-id: src-de2079a550dd332f
- resource: https://go.dev/wiki/WebAssembly
  id: go
  x-wasm-source-id: src-a8bf6dd5d6da816a
- resource: https://tinygo.org/docs/guides/webassembly/wasm/
  id: tinygo
  x-wasm-source-id: src-5228e95d36a19661
- resource: https://github.com/cloudflare/workers-rs/releases/tag/v0.9.0
  id: rust
  x-wasm-source-id: src-ebf1744026be228c
x-wasm-id: 41e21bac-990f-4fba-9dd9-7fdf72c15b9f
id: 41e21bac-990f-4fba-9dd9-7fdf72c15b9f
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T14:26:09+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
x-wasm-word-count: 117
x-wasm-outbound-links:
- https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/
- https://go.dev/wiki/WebAssembly
- https://tinygo.org/docs/guides/webassembly/wasm/
- https://github.com/cloudflare/workers-rs/releases/tag/v0.9.0
x-wasm-backlinks:
- source: refined/index.md
  id: null
  line: 3
---

# Workers integration evidence

The Workers JavaScript guide describes an already compiled module passed to the JavaScript instantiation API. Go's JavaScript target and TinyGo's corresponding target both require runtime helpers, with independent compiler and glue versions. Rust library bindings add a JavaScript adapter and the complete Rust Worker adds generated host dispatch. [^host] [^go] [^tinygo] [^rust]

The local receipts for Wrangler 4.170.0 and workerd 1.20261129.1 cover [standard Go](../cloudflare/go-worker.md), [TinyGo](../cloudflare/tinygo-worker.md), [Rust behind TypeScript](../cloudflare/rust-module-worker.md), and [a Rust Worker](../cloudflare/rust-worker.md). The Go fixture exercises a host callback during the runtime lifetime. The TinyGo fixture uses reactor startup. The Rust module fixture supplies an already compiled module to the generated glue and the Rust Worker tests generated output plus a missing-entry diagnosis.

Captured records include [host](../captured/src-de2079a550dd332f.md), [go](../captured/src-a8bf6dd5d6da816a.md), [tinygo](../captured/src-5228e95d36a19661.md), [rust](../captured/src-ebf1744026be228c.md).

[^host]: [Workers JavaScript Wasm](https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/)
[^go]: [Go Wasm wiki](https://go.dev/wiki/WebAssembly)
[^tinygo]: [TinyGo Wasm guide](https://tinygo.org/docs/guides/webassembly/wasm/)
[^rust]: [workers-rs v0.9.0](https://github.com/cloudflare/workers-rs/releases/tag/v0.9.0)
