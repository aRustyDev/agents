# TinyGo Worker build handoff

Copy this whole directory into a new workspace. The package contains the TinyGo reactor, release-matched glue, TypeScript caller, locked Wrangler config, and Wrangler 4.170.0 dry-run output. The Worker uses compatibility date `2026-12-01` with no explicit flags.

Run preflight with Python 3.11+ and wasm-tools 1.264.0. It recomputes the sizes and SHA-256 digests, checks both Wasm copies, and verifies the import inventory and typed exports without initializing the guest.

```sh
python3 verify_handoff.py .
```

For a TypeScript Worker, keep `build/main.wasm` and `build/wasm_exec.js` together. Import the shim and statically import the Wasm. Create a fresh `Go` instance per request, instantiate with its `importObject`, await `go.run(instance)` to dispatch to `_initialize()`, then call `instance.exports.add(i32, i32) -> i32`. The exact imports and file digests are in [receipt.json](receipt.json).

The included fixture can run from this directory with Node 26.14.0 and npm 11.21.3. Install the lockfile and start the local worker with `npm ci` and `npm run dev`. The handler returns `42` for `GET /`. Wrangler inlined the shim into `wrangler/worker.js`; that entry imports the exact `*-main.wasm` sidecar named in the receipt. The source map and Wrangler-generated README accompany the dry-run export.
