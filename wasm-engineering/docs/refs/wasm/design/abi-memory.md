---
type: Design Guide
title: Design the WebAssembly ABI and memory lifecycle
description: Define imports, exports, initialization, ownership, and failure behavior at the Wasm boundary.
tags:
- abi
- linear-memory
- imports
- exports
- wasm-bindgen
- wit
- debugging
status: stable
x-wasm-stage: distilled
sources:
- resource: https://webassembly.github.io/spec/core/
  id: s1
  x-wasm-source-id: src-9a44ac5a4163d719
- resource: https://webassembly.github.io/spec/js-api/
  id: s2
  x-wasm-source-id: src-a31e2c40cff8095c
- resource: https://github.com/bytecodealliance/wasm-tools
  id: s3
  x-wasm-source-id: src-f1a1d8754ad77a16
- resource: https://developer.mozilla.org/en-US/docs/WebAssembly/Reference/JavaScript_interface/Memory/grow
  id: s4
  x-wasm-source-id: src-66f4c74bf6e845ae
- resource: https://wasm-bindgen.github.io/wasm-bindgen/reference/types.html
  id: s5
  x-wasm-source-id: src-8deb2112ec865db3
- resource: https://github.com/WebAssembly/component-model/blob/main/design/mvp/CanonicalABI.md
  id: s6
  x-wasm-source-id: src-92cade68fd01fedf
- resource: https://developers.cloudflare.com/workers/reference/how-workers-works/
  id: s7
  x-wasm-source-id: src-a59a3164e5f546ac
x-wasm-id: 29a172f0-5f7f-4078-9bcf-cd48b9b4a736
id: 29a172f0-5f7f-4078-9bcf-cd48b9b4a736
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T14:22:08+00:00'
x-wasm-review-state: approved
x-wasm-needs:
- verification
x-wasm-word-count: 476
x-wasm-outbound-links:
- https://webassembly.github.io/spec/core/
- https://webassembly.github.io/spec/js-api/
- https://github.com/bytecodealliance/wasm-tools
- https://developer.mozilla.org/en-US/docs/WebAssembly/Reference/JavaScript_interface/Memory/grow
- https://wasm-bindgen.github.io/wasm-bindgen/reference/types.html
- https://github.com/WebAssembly/component-model/blob/main/design/mvp/CanonicalABI.md
- https://developers.cloudflare.com/workers/reference/how-workers-works/
x-wasm-backlinks:
- source: cloudflare/worker-abi.md
  id: d2574835-4933-4ebf-87c3-233eb1e7df98
  line: 13
- source: guides/diagnose.md
  id: 0e6afa9f-f3b0-4d43-8718-8ca14361b27b
  line: 17
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 10
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 11
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 13
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 17
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 19
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 26
- source: wasm/design/host-boundaries.md
  id: e926d638-14c4-4da0-9ffe-4ccebe0a5d58
  line: 12
- source: wasm/hosts.md
  id: 24a30603-c474-4586-a010-d3c6f5e6b610
  line: 4
- source: wasm/index.md
  id: null
  line: 8
- source: wasm/refined/js-host-probes.md
  id: 4eb1191f-7924-4b96-afa3-081c97649cfa
  line: 55
- source: wasm/toolchains.md
  id: 50073bc8-8aba-4ffc-b336-9adddbc9aee0
  line: 16
---

# Design the WebAssembly ABI and memory lifecycle

## Identify the binary and contract

The core binary format stores typed definitions for functions, memories, tables, globals, and imports and exports. WebAssembly text format (WAT) gives a readable view. `wasm-tools validate artifact.wasm` checks structure and instruction typing under the tool’s feature set. `wasm-tools print artifact.wasm` shows the format and import declarations. A successful host test also depends on the host’s proposal support, import objects, and initialization rules. [^s1][^s3]

Record the compiler and target, expected import namespace/name/kind/signature, exported operations, and runtime entry sequence. For a compiled core module, `WebAssembly.Module.imports(module)` and `.exports(module)` inventory names and kinds. Use the textual binary inspection for types. In JavaScript, instantiating a `WebAssembly.Module` yields an `Instance`, while instantiating from bytes yields `{module, instance}`. [^s1][^s2]

## Define ownership across calls

- Use a small scalar contract to prove the path. Define signedness, range, and error representation. At the JavaScript core boundary, map Wasm `i64` to `BigInt`. Keep numeric widths explicit in the API. [^s2]
- If managing bytes directly, define the memory, pointer and length units, encoding, allocator, deallocator, and owner for each buffer. Validate offset and length against the current buffer before creating a view. For UTF-8, use byte length. Copy a returned buffer before a call that can free or overwrite it, or give the caller an explicit release operation. [^s1][^s2]
- Recreate views after any call that may grow memory. With a fixed-length buffer, standard unshared growth can detach the old buffer. For shared memory, the original buffer keeps its prior length, and reading `memory.buffer` again exposes the larger range. Explicitly treat any resizable-buffer use as a separate host feature. [^s2][^s4]
- Match the bindings to the actual artifact. `wasm-bindgen` describes conversion for supported Rust/JS types, and the WIT Canonical ABI defines lifting and lowering for component values. Keep their generated lifecycle and resource-release operations in the call path. [Rust Worker module bindings](../../cloudflare/rust-module-worker.md) [^s5][^s6]

## Separate failure stages and state lifetimes

For core modules in a JS host, use the failing stage to choose the next check. For a `CompileError`, inspect format and target features. For a `LinkError`, compare the import object against the binary. For a `RuntimeError`, capture the trap and test the relevant memory, initialization, or application invariant. Also check ordinary exceptions from loader code and host callbacks. [^s1][^s2]

Initialize once per isolate for stateless Workers code where the documented library lifecycle permits it. Keep request data and release responsibility scoped to the request, especially when the handler awaits I/O. A Workers instance can interleave requests on the event loop. For reusable modules, test two separate requests and overlapping calls where the binding accepts asynchronous work. [^s7]

Verify one correct result, a malformed input, memory growth when enabled, expected cleanup, and any host import documented as optional. The [local JS host probe](../refined/js-host-probes.md) includes a fixed-buffer growth check on Node 26.14.0. Use the [host guide](../hosts.md) when the failure points to a different runtime.

The [Workers ABI fixture](../../cloudflare/worker-abi.md) exercises owned UTF-8 buffers, a growing memory, successful and failed cleanup paths, and overlapping requests.

[^s1]: [WebAssembly Core Specification 3.0, 2026-12-02 draft](https://webassembly.github.io/spec/core/)
[^s2]: [WebAssembly JavaScript interface, 2026-12-03 editor’s draft](https://webassembly.github.io/spec/js-api/)
[^s3]: [Bytecode Alliance binary inspection and validation tools](https://github.com/bytecodealliance/wasm-tools)
[^s4]: [MDN JavaScript memory growth and buffer behavior](https://developer.mozilla.org/en-US/docs/WebAssembly/Reference/JavaScript_interface/Memory/grow)
[^s5]: [wasm-bindgen supported interop types](https://wasm-bindgen.github.io/wasm-bindgen/reference/types.html)
[^s6]: [Component Model Canonical ABI](https://github.com/WebAssembly/component-model/blob/main/design/mvp/CanonicalABI.md)
[^s7]: [Cloudflare Workers isolate and concurrency model](https://developers.cloudflare.com/workers/reference/how-workers-works/)
