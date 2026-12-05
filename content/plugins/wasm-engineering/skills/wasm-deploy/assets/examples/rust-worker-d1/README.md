# Complete Rust Worker with local D1

Use the Rust, wasm-bindgen, and worker-build versions required by the [complete Rust Worker](../rust-worker/README.md). The D1 fixture adds a local `DB` binding and a SQL migration for keyed records.

From the agents checkout, run the acceptance checks with a fresh local database.

```sh
python3 packages/tools/wasm/worker_scenarios.py rust-worker-d1 .cache/receipts --install
```

For a manual run from this directory, apply the local migration and give Wrangler the same state directory when it starts.

```sh
npm ci
state=$(mktemp -d)
npm exec -- wrangler d1 migrations apply wasm-engineering-local --local --persist-to "$state"
npm run dev -- --persist-to "$state"
```

In another terminal, write and read a keyed record.

```sh
curl -fsS -X PUT -H 'Content-Type: application/json' \
  -d '{"value":"persisted"}' http://127.0.0.1:8787/records/primary
curl -fsS http://127.0.0.1:8787/records/primary
```

Restart the Worker with the same state directory and repeat the read. The automated checks also send malformed JSON and write distinct keys concurrently. The runner cleans up its temporary state after recording the results.
