---
type: Workflow
title: Compose WIT components and verify Wasmtime and Node
description: Build typed provider and consumer components, verify wiring, and check the native and transpiled results.
tags:
- component-model
- wit
- wac
- wasmtime
- jco
- node
status: stable
x-wasm-stage: distilled
sources:
- resource: https://github.com/bytecodealliance/wasm-tools
  id: tools
  x-wasm-source-id: src-f1a1d8754ad77a16
- resource: https://github.com/bytecodealliance/wac/tree/v0.12.0
  id: wac
- resource: https://docs.wasmtime.dev/cli-options.html
  id: wasmtime
  x-wasm-source-id: src-e5a2af0d5a169740
- resource: https://bytecodealliance.github.io/jco/transpiling.html
  id: jco
x-wasm-review-state: approved
x-wasm-needs: []
verified:
- by: process:secondary-hosts-component-compose
  at: '2026-12-03T15:46:12+00:00'
x-wasm-id: 01492b6c-bfd9-432d-b7ff-5556d7e2f3b4
id: 01492b6c-bfd9-432d-b7ff-5556d7e2f3b4
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T15:50:19+00:00'
x-wasm-word-count: 182
x-wasm-outbound-links:
- https://github.com/bytecodealliance/wasm-tools
- https://github.com/bytecodealliance/wac/tree/v0.12.0
- https://docs.wasmtime.dev/cli-options.html
- https://bytecodealliance.github.io/jco/transpiling.html
x-wasm-backlinks:
- source: wasm/hosts.md
  id: 24a30603-c474-4586-a010-d3c6f5e6b610
  line: 28
- source: wasm/index.md
  id: null
  line: 6
---

# Compose WIT components and verify Wasmtime and Node

1. Start with the provider and consumer WIT worlds and match interface package versions and function types. The example authors tiny wasm32 canonical ABI inputs in WAT. Use `wasm-tools component embed` and `component new` to turn each input into a component. A language binding generator can produce the metadata during its build. [^tools]
2. Plug the consumer with the provider using WAC. Validate the resulting bytes and inspect the composed WIT with `wasm-tools component wit`. The expected export is `answer: func(input: s32) -> s32`, with zero imports. If composition fails, compare the two worlds' namespace, version, and function types. The example deliberately rejects a provider with the same interface name and an `s64` signature. [^wac]
3. Call `wasmtime run --invoke 'answer(20)' composed.wasm`. Transpile the same component with jco and invoke the generated ESM in Node. Set `--base64-cutoff 0` when auditing the emitted core binaries separately. Package the ESM and its core Wasm sidecars together. [^wasmtime] [^jco]

Run the `component-compose` lane in the [example](../../../examples/secondary-hosts/README.md). With wasm-tools 1.264.0, WAC 0.12.0, WIT package `example:math@0.1.0`, Wasmtime 51.0.0, jco 1.43.0, and Node 26.14.0 on macOS arm64, both host paths returned `42`. The component uses no WASI imports. If adapting this to a WASI world, record its interface versions and the implementations supplied to each host. [^jco]

[^tools]: [wasm-tools component commands](https://github.com/bytecodealliance/wasm-tools)
[^wac]: [WAC 0.12.0 composition tooling](https://github.com/bytecodealliance/wac/tree/v0.12.0)
[^wasmtime]: [Wasmtime CLI invocation](https://docs.wasmtime.dev/cli-options.html)
[^jco]: [jco transpilation and imports](https://bytecodealliance.github.io/jco/transpiling.html)
