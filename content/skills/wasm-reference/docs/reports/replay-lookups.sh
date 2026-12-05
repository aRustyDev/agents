#!/bin/sh
set -eu

qa=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
workspace=$(CDPATH='' cd -- "$qa/../../.." && pwd)
sources="$workspace/content/skills/wasm-reference/assets/examples"
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT HUP INT TERM
python=${WASM_REFERENCE_PYTHON:-python3}

export XDG_CACHE_HOME="$scratch/cache"
export GOCACHE="$scratch/go-cache"
export GOTOOLCHAIN=local

tinygo version
tinygo build -help > "$scratch/tinygo-help.txt" 2>&1
grep -A 1 -- '-buildmode string' "$scratch/tinygo-help.txt"
wasm-tools --version
wasm-tools component wit --help > "$scratch/component-wit-help.txt"
grep -F 'Usage: wasm-tools component wit [OPTIONS] [INPUT]' "$scratch/component-wit-help.txt"
wasm-opt --version

cp "$sources/secondary-hosts/composition/world.wit" "$sources/secondary-hosts/composition/provider.wat" "$scratch"
cd "$scratch"
wasm-tools component embed world.wit --world provider provider.wat -o provider.core.wasm
wasm-tools component new provider.core.wasm -o provider.wasm
wasm-tools validate provider.wasm
wasm-tools component wit provider.wasm > provider.recovered.wit
cmp provider.recovered.wit "$qa/receipts/provider.recovered.wit"

version=$(tinygo version | awk '{print $3}')
flags=$("$python" "$qa/check_reference.py" --installed-version "$version" --consume tinygo-reactor)
flags=$(printf '%s\n' "$flags" | tail -1)
if "$python" "$qa/check_reference.py" --installed-version "$version" --consume unknown-tinygo-version > unknown.log 2>&1; then
    printf '%s\n' 'Unknown-version receipt incorrectly allowed a build' >&2
    exit 1
fi
grep -F 'unknown-version' unknown.log
if "$python" "$qa/check_reference.py" --installed-version 0.44.0 --consume tinygo-reactor > mismatch.log 2>&1; then
    printf '%s\n' 'Version mismatch incorrectly allowed a build' >&2
    exit 1
fi
grep -F 'requested 0.44.0' mismatch.log

if [ -n "${WASM_REFERENCE_REACTOR_PAIR:-}" ]; then
    cp "$WASM_REFERENCE_REACTOR_PAIR/main.wasm" reactor.wasm
    cp "$WASM_REFERENCE_REACTOR_PAIR/wasm_exec.js" .
    printf '%s\n' 'Checking the staged discovery build output'
else
    cp "$sources/tinygo/main.go" .
    "$python" - "$flags" <<'PYTHON'
import json
import subprocess
import sys

subprocess.run(['tinygo', 'build', *json.loads(sys.argv[1]), '-o', 'reactor.wasm', './main.go'], check=True)
PYTHON
    cp "$(tinygo env TINYGOROOT)/targets/wasm_exec.js" wasm_exec.js
fi
cmp "$(tinygo env TINYGOROOT)/targets/wasm_exec.js" wasm_exec.js
wasm-tools validate reactor.wasm
wasm-tools print reactor.wasm > reactor.wat
grep -F '(export "_initialize"' reactor.wat
grep -F '(export "add"' reactor.wat
node - <<'JS'
const assert = require('node:assert/strict');
const fs = require('node:fs');
require('./wasm_exec.js');
(async () => {
    const go = new globalThis.Go();
    const { instance } = await WebAssembly.instantiate(fs.readFileSync('reactor.wasm'), go.importObject);
    await go.run(instance);
    assert.equal(instance.exports.add(20, 22), 42);
    assert.equal(instance.exports.add(2, 5), 7);
    console.log('PASS Node shim and reactor return 42 and 7');
})().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
JS
shasum -a 256 provider.wasm provider.recovered.wit reactor.wasm wasm_exec.js
