#!/bin/sh
set -eu

tinygo_root=$(tinygo env TINYGOROOT)
mkdir -p build
tinygo build -target=wasm -buildmode=c-shared -trimpath -o build/main.wasm ./main.go
cp "$tinygo_root/targets/wasm_exec.js" build/wasm_exec.js
