# Local Workers compatibility regression

The runner uses the Rust module and complete Rust Worker fixtures. Install Rust 1.100.1 with the `wasm32-unknown-unknown` target, `wasm-bindgen-cli` 0.2.130, and `worker-build` 0.9.0. Use Node.js and npm as documented for the [Rust module](../rust-module/README.md) and [complete Worker](../rust-worker/README.md).

Run from the skill root.

```sh
python3 tools/worker_scenarios.py worker-compat .cache/receipts --install
```

The runner uses separate clean build directories for both copies of each fixture. Each comparison then reuses the first generated build, packages it with the selected Wrangler, and checks local HTTP. The cases are Wrangler 4.170.0, Wrangler 4.169.0, and Wrangler 4.170.0 with `legacy_module_registry`. Each uses the same compatibility date. Resolved workerd versions appear in the receipt.

The raw dry-run hashes include Wrangler's generated README and source maps. The repeatability check normalizes the README timestamp and temporary fixture paths in source-map fields. The JavaScript and Wasm payload hashes are compared directly. The mismatch case combines a Rust library initializer and a complete Rust Worker binary in a disposable Worker and checks the rejected import.
