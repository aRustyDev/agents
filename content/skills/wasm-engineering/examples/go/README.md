# Go Wasm in a TypeScript Worker

Use Go 1.27.4 and Node.js 26.14.0. Wrangler 4.170.0 and workerd 1.20261129.1 are pinned by `package-lock.json`.

```sh
npm ci
npm run build
npm run dev -- --ip 127.0.0.1 --port 8871
```

From another terminal, run this command twice. Each request should return HTTP 200 and the body `42`.

```sh
curl -fsS -i http://127.0.0.1:8871/
```

The build uses `GOOS=js GOARCH=wasm` and copies `lib/wasm/wasm_exec.js` from the same compiler. Wrangler imports the artifact as a compiled `WebAssembly.Module`. Each request instantiates it with the compiler's `gojs` imports and the fixture's `fixture.invoke` import. When `main` calls `invoke`, the handler calls the Wasm `add` export while Go is initialized. `go.run` resolves after `main` exits.

The local test covered three sequential and four concurrent requests at compatibility date `2026-12-01` with an empty explicit flag list. See `smoke-receipt.json` for the artifact inventory and results.
