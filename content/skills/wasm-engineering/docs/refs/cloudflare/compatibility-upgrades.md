---
type: Workflow
title: Compare Workers Wasm builds across compatibility changes
description: Reproduce pinned Rust builds, inspect packaged artifacts, and isolate Wrangler and module registry
  changes.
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
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T15:14:58+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
verified:
- by: process:worker-compat-local-workerd
  at: '2026-12-03T15:18:02+00:00'
x-wasm-id: 03585061-c439-4be3-9d5f-732d60b89a98
id: 03585061-c439-4be3-9d5f-732d60b89a98
x-wasm-word-count: 195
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

[^bundle]: [Wrangler bundling](https://developers.cloudflare.com/workers/wrangler/bundling/)
[^registry]: [Workers module registry compatibility flag](https://developers.cloudflare.com/workers/configuration/compatibility-flags/#new-module-registry)
[^prior]: [Wrangler 4.169.0 release](https://github.com/cloudflare/workers-sdk/releases/tag/wrangler%404.169.0)
