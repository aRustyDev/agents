---
type: Workflow
title: Compare Workers Wasm builds across compatibility changes
description: Compare Go, TinyGo and Rust guest builds, matching loaders and Wrangler runtimes.
tags:
- cloudflare-workers
- wasm
- wrangler
- compatibility
- reproducibility
status: stable
x-wasm-stage: distilled
sources:
- resource: https://developers.cloudflare.com/workers/wrangler/bundling/
  id: bundle
  x-wasm-source-id: src-9c14decb7a2890e6
- resource: https://developers.cloudflare.com/workers/configuration/compatibility-flags/#new-module-registry
  id: registry
- resource: https://github.com/cloudflare/workers-sdk/releases/tag/wrangler%404.169.0
  id: prior
- resource: urn:wasm-engineering:receipts:go-upgrades
  id: matrix
- resource: urn:wasm-engineering:receipts:hosted-mixed-rollout
  id: mixed
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T15:14:58+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
verified:
- by: process:worker-compat-local-workerd
  at: '2026-12-03T15:18:02+00:00'
- by: process:go-upgrades
  at: '2026-12-03T17:13:54+00:00'
- by: process:mixed-rust-d1-offline-replay
  at: '2026-12-03T23:50:49+00:00'
x-wasm-id: 03585061-c439-4be3-9d5f-732d60b89a98
id: 03585061-c439-4be3-9d5f-732d60b89a98
x-wasm-word-count: 399
x-wasm-outbound-links:
- https://developers.cloudflare.com/workers/wrangler/bundling/
- https://developers.cloudflare.com/workers/configuration/compatibility-flags/#new-module-registry
- https://github.com/cloudflare/workers-sdk/releases/tag/wrangler%404.169.0
x-wasm-backlinks:
- source: cloudflare/index.md
  id: null
  line: 8
- source: cloudflare/release-and-observe.md
  id: 34f59b53-c97a-4d1d-b768-80f81f63c3f7
  line: 4
---

# Compare Workers Wasm builds across compatibility changes

Run this workflow before changing Wrangler, workerd, the module registry, or generated Wasm and JavaScript together. Evaluate the [Rust module](rust-module-worker.md) and [complete Rust Worker](rust-worker.md) as separate artifact paths. [^bundle]

1. Build the pinned fixture twice in clean source and Cargo target directories. Record the Wasm hash and imports and exports, generated JavaScript hashes, and all raw dry-run hashes. Compare payload bytes directly. Normalize Wrangler's generated timestamp and absolute fixture paths in source maps before comparing those metadata files. [^bundle]
2. Use the same generated artifacts for every runtime comparison. Compare Wrangler 4.169.0 and 4.170.0 with the same Worker configuration, and record the workerd version resolved by each Wrangler installation. Then keep Wrangler 4.170.0 and compatibility date `2026-12-01` fixed and set only `legacy_module_registry`. [^prior] [^registry]
3. For each case, confirm the dry-run bundle contains the matching Wasm and a JavaScript entrypoint. Check the local HTTP result. The negative case pairs the Rust library initializer with the complete Rust Worker binary and requires an error naming the incompatible import namespace. Keep each generated loader with the binary from its build. [^bundle]

Run `python3 tools/worker_scenarios.py worker-compat .cache/receipts --install` from the skill root. The receipt scopes byte reproducibility and compatibility to the versions, artifact paths, and local host it exercised.

## Go and TinyGo upgrades

Follow `examples/worker-compat/README.md` to select the two Go and TinyGo distributions and run `tools/go_upgrades.py`. The runner pins each compiler's own glue, keeps the guest/glue pair fixed across two Wrangler packages, compares import/export inventories and hashes, and exercises repeated requests. Diagnose a swapped family's loader at instantiation using the missing import from the local engine. Inspect `reports/worker-p0/go-upgrades.json` for the eight exact configurations, raw payload digests and negative controls. Interpret each result at its recorded target, compatibility date and local workerd version. [^matrix]

## Change one setting on hosted Workers

Take a readback of the baseline version, including both modules, their byte hashes, the entry point, bindings, date, flags and usage settings. Upload the same Rust package with one changed setting, compare the readbacks, then probe each version under single-version traffic. Verify the version from each request's Worker trace. Finish by restoring the baseline and checking persistent state. The mixed rollout runbook in `examples/worker-release/README.md` includes the commands. [^mixed]

On dedicated staging at compatibility date `2026-12-01`, A and its candidate differed by the `legacy_module_registry` flag. The identity and D1 lookup each returned HTTP 200 under both configurations. Both rejected the same invalid write with HTTP 400. This verdict covers the tested Rust Worker and its D1 binding. The hosted engine revision was unreported. [^registry] [^mixed]


[^matrix]: Local execution receipt at `reports/worker-p0/go-upgrades.json`.
[^bundle]: [Wrangler bundling](https://developers.cloudflare.com/workers/wrangler/bundling/)
[^registry]: [Workers module registry compatibility flag](https://developers.cloudflare.com/workers/configuration/compatibility-flags/#new-module-registry)
[^prior]: [Wrangler 4.169.0 release](https://github.com/cloudflare/workers-sdk/releases/tag/wrangler%404.169.0)

[^mixed]: Hosted deployments, request traces, D1 readbacks and disposable schema control in `reports/worker-p0/hosted-mixed-rollout.json`.
