#!/bin/sh
set -eu

mkdir -p build
tinygo build -target=wasm -buildmode=c-shared -trimpath -o build/main.wasm ./main.go
cp "$(tinygo env TINYGOROOT)/targets/wasm_exec.js" build/wasm_exec.js
