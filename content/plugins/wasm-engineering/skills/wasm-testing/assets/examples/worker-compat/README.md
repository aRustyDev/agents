# Local Workers compatibility regression

The runner uses the Rust module and complete Rust Worker fixtures. Install Rust 1.100.1 with the `wasm32-unknown-unknown` target, `wasm-bindgen-cli` 0.2.130, and `worker-build` 0.9.0. Use Node.js and npm as documented for the [Rust module](../rust-module/README.md) and [complete Worker](../rust-worker/README.md).

Run from the agents checkout.

```sh
python3 packages/tools/wasm/worker_scenarios.py worker-compat .cache/receipts --install
```

The runner uses separate clean build directories for both copies of each fixture. Each comparison then reuses the first generated build, packages it with the selected Wrangler, and checks local HTTP. The cases are Wrangler 4.170.0, Wrangler 4.169.0, and Wrangler 4.170.0 with `legacy_module_registry`. Each uses the same compatibility date. Resolved workerd versions appear in the receipt.

The raw dry-run hashes include Wrangler's generated README and source maps. The repeatability check normalizes the README timestamp and temporary fixture paths in source-map fields. The JavaScript and Wasm payload hashes are compared directly. The mismatch case combines a Rust library initializer and a complete Rust Worker binary in a disposable Worker and checks the rejected import.

## Go and TinyGo compiler upgrades

From the agents checkout, install the npm lockfiles in `assets/examples/worker-compat` and `examples/go`. Supply paths to executable distributions. TinyGo also needs the Binaryen tools on PATH. Each TinyGo row uses the Go frontend from its corresponding column.

| Guest | Baseline | Candidate | Target and glue |
| --- | --- | --- | --- |
| Go | 1.26.10 | 1.27.4 | `GOOS=js GOARCH=wasm`, compiler's `lib/wasm/wasm_exec.js` |
| TinyGo | 0.44.0 | 0.45.0 | `-target=wasm -buildmode=c-shared`, compiler's `targets/wasm_exec.js` |

```sh
export GO_BASELINE=/path/to/go1.26.10/bin/go GO_CANDIDATE=/path/to/go1.27.4/bin/go
export TINYGO_BASELINE=/path/to/tinygo0.44.0/bin/tinygo TINYGO_CANDIDATE=/path/to/tinygo0.45.0/bin/tinygo
python3 packages/tools/wasm/go_upgrades.py .cache/go-upgrades.json --install
```

For each of four compiler builds the runner checks the distributed glue digest and records imports and exports. It packages the same pair under Wrangler 4.169.0 and 4.170.0 at compatibility date `2026-12-01` with empty flags. It compares the emitted Wasm to the compiler output, records the bundled JS digest, and requires three HTTP 200 responses containing `42` in each local workerd. Two additional controls substitute the other compiler family's glue and require the actual instantiation error to identify a missing import. A changed digest calls for review even when the import/export inventory is identical. The controls cover cross-family swaps. Compatibility of unmatched releases within a family remains untested. [Recorded matrix](https://github.com/aRustyDev/agents/blob/96b9de3204d0a3f2724ea0995a79b25b2bd436b4/wasm-engineering/reports/worker-p0/go-upgrades.json)
