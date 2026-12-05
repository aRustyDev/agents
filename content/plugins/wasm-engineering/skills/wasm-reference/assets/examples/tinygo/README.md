# TinyGo Wasm in a TypeScript Worker

Use TinyGo 0.45.0, Go 1.27.4, Binaryen 133, and Node.js 26.14.0. Wrangler 4.170.0 and workerd 1.20261129.1 are pinned by `package-lock.json`. Put `wasm-opt` on `PATH` or set `WASMOPT` to its executable path.

```sh
npm ci
npm run build
npm run dev -- --ip 127.0.0.1 --port 8872
```

From another terminal, run this command twice. Each request should return HTTP 200 and the body `42`.

```sh
curl -fsS -i http://127.0.0.1:8872/
```

The build uses `-target=wasm -buildmode=c-shared` and copies TinyGo's `targets/wasm_exec.js`. Each request instantiates the artifact with the glue's imports. `go.run` calls the reactor's `_initialize`, then JavaScript calls `add`. The artifact's `wasi_snapshot_preview1` imports are supplied by the TinyGo shim.

The local test covered three sequential and four concurrent requests at compatibility date `2026-12-01` with an empty explicit flag list. See `smoke-receipt.json` for the artifact inventory and results.
