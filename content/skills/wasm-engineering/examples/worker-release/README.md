# Local Workers release and rollback rehearsal

This example uses the [complete Rust Worker with D1](../rust-worker-d1/README.md). Install Rust 1.100.1 with the Wasm target, wasm-bindgen CLI 0.2.130, and worker-build 0.9.0.

From the skill root, run:

```sh
python3 tools/worker_p1.py release .cache/p1-receipts --install
```

The runner builds the fixture, dry-runs two Wrangler configurations, applies the D1 migration locally, and switches workerd from A to B and back to A. Each step checks `/version` and the workload separately. B takes a synthetic guest error path. Its captured log identifies the failing request, release, packaged Wasm digest, and execution stage. The D1 record written on B remains readable after restoring A.

The two configurations share their compiled Wasm bytes and use an isolated persistence directory. Rehearsal routes require the release variables injected by the runner. The receipt covers the local process and configuration switch. See the [release guide](../../docs/refs/cloudflare/release-and-observe.md) for the Cloudflare version and deployment procedure.
