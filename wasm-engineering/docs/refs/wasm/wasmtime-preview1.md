---
type: Workflow
title: Verify a WASI Preview 1 command in Wasmtime
description: Classify a core command, inspect its WASI import and entry point, and check its local exit.
tags:
- wasi
- wasmtime
- core-wasm
- command
status: stable
x-wasm-stage: distilled
sources:
- resource: https://docs.wasmtime.dev/cli-options.html
  id: wasmtime
  x-wasm-source-id: src-e5a2af0d5a169740
- resource: https://github.com/WebAssembly/WASI
  id: wasi
  x-wasm-source-id: src-1ba8d1a270eab295
x-wasm-review-state: approved
x-wasm-needs: []
verified:
- by: process:secondary-hosts-wasmtime-preview1
  at: '2026-12-03T15:46:11+00:00'
x-wasm-id: b8724806-67a3-4373-895f-52df15989001
id: b8724806-67a3-4373-895f-52df15989001
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T15:50:19+00:00'
x-wasm-word-count: 119
x-wasm-outbound-links:
- https://docs.wasmtime.dev/cli-options.html
- https://github.com/WebAssembly/WASI
x-wasm-backlinks:
- source: wasm/hosts.md
  id: 24a30603-c474-4586-a010-d3c6f5e6b610
  line: 28
- source: wasm/index.md
  id: null
  line: 5
---

# Verify a WASI Preview 1 command in Wasmtime

Use `wasm-tools print` to check the binary is a core module with a `wasi_snapshot_preview1` import and the `_start` export. Run it as a command in Wasmtime. Grant preopened directories only when the fixture needs one and record the grants with the result. If it fails, distinguish an unresolved import, a missing command entry point, a trap, and an application return code before adding capabilities. [^wasi] [^wasmtime]

Run the `wasmtime-preview1` lane in the [example](../../../examples/secondary-hosts/README.md). The test assembled the existing WAT into a wasm32 core command with wasm-tools 1.264.0, inspected `sched_yield`, and ran it with Wasmtime 51.0.0 on macOS arm64 using `wasmtime run -C cache=n <artifact>`. It exited `0`, with no output and no preopens. Use the [host guide](hosts.md) when selecting a launcher for a reactor or another WASI version.

[^wasmtime]: [Wasmtime CLI invocation](https://docs.wasmtime.dev/cli-options.html)
[^wasi]: [WebAssembly System Interface versions](https://github.com/WebAssembly/WASI)
