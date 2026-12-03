#!/bin/sh
set -eu

mkdir -p build
GOOS=js GOARCH=wasm go build -trimpath -o build/main.wasm ./main.go
cp "$(go env GOROOT)/lib/wasm/wasm_exec.js" build/wasm_exec.js
