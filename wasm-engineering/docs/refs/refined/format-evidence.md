---
type: Evidence Synthesis
title: Runtime format and evidence distinctions
description: Work from an observed binary and an explicit host contract when comparing targets.
tags:
- core-module
- wasi
- wit
- binary-inspection
status: stable
x-wasm-stage: refined
sources:
- resource: https://github.com/WebAssembly/spec
  id: core
  x-wasm-source-id: src-b0ff1a71d8e56814
- resource: https://github.com/WebAssembly/WASI
  id: wasi
  x-wasm-source-id: src-1ba8d1a270eab295
- resource: https://component-model.bytecodealliance.org/
  id: component
  x-wasm-source-id: src-962f42e8a58d6be5
- resource: https://github.com/bytecodealliance/wasm-tools
  id: inspect
  x-wasm-source-id: src-f1a1d8754ad77a16
x-wasm-id: ba3d2ec7-d9b3-4d2d-8bfe-d2e0de697d60
id: ba3d2ec7-d9b3-4d2d-8bfe-d2e0de697d60
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T14:26:09+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
x-wasm-word-count: 107
x-wasm-outbound-links:
- https://github.com/WebAssembly/spec
- https://github.com/WebAssembly/WASI
- https://component-model.bytecodealliance.org/
- https://github.com/bytecodealliance/wasm-tools
x-wasm-backlinks:
- source: refined/index.md
  id: null
  line: 4
---

# Runtime format and evidence distinctions

A core Wasm module declares typed imports and exports. Its binary format and instruction validation follow the core spec. The host still has to agree on namespace, function types, host resources, and lifecycle. WASI describes system interfaces, and the Component Model describes components and composition with WIT interfaces. Use those documents to identify the applicable version and host contract. [^core] [^wasi] [^component]

A tool's binary validation supports claims about the format under that tool's configuration. Instantiate it on the intended runtime and call a checked export to support a host compatibility claim. Relate [host selection](../wasm/hosts.md) to [binary diagnosis](../guides/diagnose.md). [^inspect]

Captured records include [core](../captured/src-b0ff1a71d8e56814.md), [wasi](../captured/src-1ba8d1a270eab295.md), [component](../captured/src-962f42e8a58d6be5.md), [inspect](../captured/src-f1a1d8754ad77a16.md).

[^core]: [Core specification repository](https://github.com/WebAssembly/spec)
[^wasi]: [WASI repository](https://github.com/WebAssembly/WASI)
[^component]: [Component Model documentation](https://component-model.bytecodealliance.org/)
[^inspect]: [wasm-tools](https://github.com/bytecodealliance/wasm-tools)
