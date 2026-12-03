---
type: Verification Record
title: Local core Wasm loading probes for Node and Deno
description: Reproduce named and source-phase imports and a fixed-length memory growth check with a minimal core
  module.
tags:
- nodejs
- deno
- core-module
- esm
- memory
- smoke-test
status: stable
x-wasm-stage: refined
sources:
- resource: https://nodejs.org/api/esm.html#wasm-modules
  id: s1
  x-wasm-source-id: src-5604e0fd32c46849
- resource: https://docs.deno.com/runtime/reference/wasm/#wasm-modules
  id: s2
  x-wasm-source-id: src-6b9cd962aef66d87
- resource: https://webassembly.github.io/spec/js-api/
  id: s3
  x-wasm-source-id: src-a31e2c40cff8095c
x-wasm-id: 4eb1191f-7924-4b96-afa3-081c97649cfa
id: 4eb1191f-7924-4b96-afa3-081c97649cfa
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T14:22:09+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
x-wasm-word-count: 138
x-wasm-outbound-links:
- https://nodejs.org/api/esm.html#wasm-modules
- https://docs.deno.com/runtime/reference/wasm/#wasm-modules
- https://webassembly.github.io/spec/js-api/
x-wasm-backlinks:
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 8
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 15
- source: guides/glossary.md
  id: 09469505-22c4-4175-953c-259f269aa528
  line: 17
- source: refined/index.md
  id: null
  line: 5
- source: wasm/design/abi-memory.md
  id: 29a172f0-5f7f-4078-9bcf-cd48b9b4a736
  line: 23
- source: wasm/hosts.md
  id: 24a30603-c474-4586-a010-d3c6f5e6b610
  line: 16
verified:
- by: process:node-deno-host-probes
  at: '2026-12-03T14:26:09+00:00'
---

# Local core Wasm loading probes for Node and Deno

This 2026-12-03 test used macOS arm64, Node 26.14.0 and Deno 2.9.8. The fixture is a hand-encoded core module declaring an `add(i32, i32) -> i32` export and zero imports. It requires no guest compiler or JavaScript glue. The documented Node source import, Deno typed export, and JS API memory lifecycle are the contracts exercised. [^s1][^s2][^s3]

## Reproduce

Run the following in a shell with Node and Deno installed. The temporary directory holds the artifact, guest consumers, and Deno cache.

```sh
set -eu
wasm_probe_dir=$(mktemp -d)
trap 'rm -rf "$wasm_probe_dir"' EXIT

node --input-type=module - "$wasm_probe_dir" <<'JS'
import { writeFileSync } from 'node:fs';
import { join } from 'node:path';
const bytes = '0061736d0100000001070160027f7f017f030201000707010361646400000a09010700200020016a0b';
writeFileSync(join(process.argv[2], 'add.wasm'), Buffer.from(bytes, 'hex'));
JS

cat > "$wasm_probe_dir/node.mjs" <<'JS'
import assert from 'node:assert/strict';
import source module from './add.wasm';
import { add } from './add.wasm';
assert(module instanceof WebAssembly.Module);
assert.deepEqual(WebAssembly.Module.imports(module), []);
assert.equal(add(20, 22), 42);
const instance = await WebAssembly.instantiate(module, {});
assert.equal(instance.exports.add(20, 22), 42);
const memory = new WebAssembly.Memory({ initial: 1, maximum: 2 });
const priorView = new Uint8Array(memory.buffer);
assert.equal(memory.grow(1), 1);
assert.equal(priorView.byteLength, 0);
assert.equal(new Uint8Array(memory.buffer).byteLength, 131072);
console.log(JSON.stringify({ runtime: process.version, result: 42, priorViewBytes: priorView.byteLength }));
JS

cat > "$wasm_probe_dir/deno.ts" <<'TS'
import { add } from './add.wasm';
const result: number = add(20, 22);
if (result !== 42) throw new Error(`expected 42, received ${result}`);
console.log(JSON.stringify({ runtime: Deno.version.deno, result }));
TS

node "$wasm_probe_dir/node.mjs"
DENO_DIR="$wasm_probe_dir/cache" deno check "$wasm_probe_dir/deno.ts"
DENO_DIR="$wasm_probe_dir/cache" deno run "$wasm_probe_dir/deno.ts"
```

## Observations

- Node returned `42` through both import paths. The instance-phase import issued the documented experimental warning. The prior memory view had zero bytes after growth.
- Deno type-checking passed and the named module import returned `42`.
- This probe covers core-module linking with an empty import set. Test each real import and guest launcher on the chosen host. See [host routing](../hosts.md) and [ABI ownership](../design/abi-memory.md).

[^s1]: [Node.js 26.14.0 Wasm ESM documentation](https://nodejs.org/api/esm.html#wasm-modules)
[^s2]: [Deno typed Wasm module imports](https://docs.deno.com/runtime/reference/wasm/#wasm-modules)
[^s3]: [WebAssembly JS API, 2026-12-03 editor’s draft](https://webassembly.github.io/spec/js-api/)
