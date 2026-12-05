# Workers UTF-8 buffer ABI

This Worker calls a Rust core module through numeric pointers and byte lengths. Rust 1.100.1 builds the `wasm32-unknown-unknown` target. The npm lockfile pins Wrangler 4.170.0 and workerd 1.20261129.1.

From the agents checkout, install the pinned npm package and run the local checks.

```sh
python3 packages/tools/wasm/worker_scenarios.py worker-abi .cache/receipts --install
```

To try the endpoint manually, run `npm run dev` in this directory after installing with `npm ci`. In another terminal, send a UTF-8 fixture.

```sh
curl -fsS --data-binary 'café 東京' 'http://127.0.0.1:8787/transform?mode=grow'
```

Expect `CAFé 東京`, an input length of 12 bytes, at least one new memory page, and zero outstanding allocations. The guest uppercases ASCII letters and preserves the other UTF-8 bytes. The runner also asserts cleanup when the guest rejects malformed input or returns invalid UTF-8. Its overlap check places two requests in the same isolate across an await and checks their separate results.
