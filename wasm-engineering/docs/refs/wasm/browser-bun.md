---
type: Workflow
title: Smoke-test a core module in Chromium and Bun
description: Verify a browser streaming loader, shared-memory fallback, and Bun source and bundled assets.
tags:
- browser
- bun
- core-wasm
- interop
status: stable
x-wasm-stage: distilled
sources:
- resource: https://webassembly.github.io/spec/web-api/
  id: web
- resource: https://html.spec.whatwg.org/multipage/webappapis.html#cross-origin-isolation
  id: isolation
- resource: https://bun.com/docs/bundler/loaders
  id: bun
  x-wasm-source-id: src-e25bd85c0bd9b53d
x-wasm-review-state: approved
x-wasm-needs: []
verified:
- by: process:secondary-hosts-browser
  at: '2026-12-03T15:46:11+00:00'
- by: process:secondary-hosts-bun
  at: '2026-12-03T15:46:11+00:00'
x-wasm-id: 77a502a5-7c7c-428b-9dec-c154402427f7
id: 77a502a5-7c7c-428b-9dec-c154402427f7
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T15:50:19+00:00'
x-wasm-word-count: 193
x-wasm-outbound-links:
- https://webassembly.github.io/spec/web-api/
- https://html.spec.whatwg.org/multipage/webappapis.html#cross-origin-isolation
- https://bun.com/docs/bundler/loaders
x-wasm-backlinks:
- source: wasm/hosts.md
  id: 24a30603-c474-4586-a010-d3c6f5e6b610
  line: 17
- source: wasm/index.md
  id: null
  line: 4
---

# Smoke-test a core module in Chromium and Bun

For browser streaming, serve a core module as `application/wasm` and pass the response and import object to `WebAssembly.instantiateStreaming`. Verify MIME at the URL serving the artifact. Use `crossOriginIsolated` to select the shared-memory artifact, with a regular core module as the fallback. The example sends COOP `same-origin` and COEP `require-corp` on the isolated page and proves the exported memory is backed by a `SharedArrayBuffer`. This checks the memory prerequisite for threading. [^web] [^isolation]

For a Bun core module with a custom import object, inspect the asset import before wiring the host. In Bun 1.4.5 the run observed a source-level absolute path and a relative asset path after a `--target=bun` build. Resolve the relative path against the emitted JS module's URL, read the bytes, and pass the actual imports to `WebAssembly.instantiate`. Deliver the generated Wasm asset beside that JS file. [^bun]

Run the browser and Bun lanes from the [example](../../../examples/secondary-hosts/README.md). The receipts record wasm-tools 1.264.0 WAT-to-wasm32 core assembly, Chromium 160.0.8171.0 and Bun 1.4.5 on macOS arm64. Both browser routes and both Bun invocation paths returned `42`. If the browser fails, check response headers and asset URLs before changing the guest. If the Bun bundle fails, check the output directory and relative asset resolution.

[^web]: [WebAssembly Web API](https://webassembly.github.io/spec/web-api/)
[^isolation]: [HTML cross-origin isolation](https://html.spec.whatwg.org/multipage/webappapis.html#cross-origin-isolation)
[^bun]: [Bun loaders](https://bun.com/docs/bundler/loaders)
