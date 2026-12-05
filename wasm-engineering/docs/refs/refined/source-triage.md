---
type: Evidence Synthesis
title: Source authority and historical references
description: Use surveys to discover topics and versioned official sources to decide compatibility.
tags:
- provenance
- review
- source-authority
status: stable
x-wasm-stage: refined
sources:
- resource: https://webassembly.org/features/
  id: features
  x-wasm-source-id: src-5c221f919865aaed
- resource: https://github.com/bytecodealliance/lucet
  id: lucet
  x-wasm-source-id: src-efcf699c9dccb70c
- resource: https://github.com/bytecodealliance/wasmtime
  id: wasmtime
  x-wasm-source-id: src-b1a9fa0880e78c92
x-wasm-id: f25964c5-1cb4-450d-85cf-a64a7645eadf
id: f25964c5-1cb4-450d-85cf-a64a7645eadf
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T14:26:09+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
x-wasm-word-count: 88
x-wasm-outbound-links:
- https://webassembly.org/features/
- https://github.com/bytecodealliance/lucet
- https://github.com/bytecodealliance/wasmtime
x-wasm-backlinks:
- source: refined/index.md
  id: null
  line: 7
---

# Source authority and historical references

Surveys and catalogs give candidate targets and search terms. A feature table can help locate the relevant engine or proposal, then the host's documentation and locally pinned version establish the applicable contract. Check the actual binary and intended runtime for any proposal the module requires. [^features]

The archived Lucet repository points to Wasmtime. Preserve the historical link in the acquisition manifest and use current Wasmtime documentation for a Wasmtime task. Record historical observations with their original toolchain and result. [^lucet] [^wasmtime]

Captured records include [features](../captured/src-5c221f919865aaed.md), [lucet](../captured/src-efcf699c9dccb70c.md).

[^features]: [WebAssembly feature status](https://webassembly.org/features/)
[^lucet]: [Lucet repository](https://github.com/bytecodealliance/lucet)
[^wasmtime]: [Wasmtime repository](https://github.com/bytecodealliance/wasmtime)
