---
type: Workflow
title: Verify D1 persistence from a complete Rust Worker
description: Apply a local D1 migration, use bound SQL parameters, and verify records across a workerd restart.
tags:
- cloudflare-workers
- rust
- d1
- persistence
- local-development
status: stable
x-wasm-stage: distilled
sources:
- resource: https://developers.cloudflare.com/d1/best-practices/local-development/
  id: local
- resource: https://developers.cloudflare.com/workers/languages/rust/
  id: rust
  x-wasm-source-id: src-5f5d08351311a5e3
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T15:12:54+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
verified:
- by: process:rust-worker-d1-local-workerd
  at: '2026-12-03T15:18:08+00:00'
x-wasm-id: 719a5a2e-c1c6-4181-a43f-2d898da74916
id: 719a5a2e-c1c6-4181-a43f-2d898da74916
x-wasm-word-count: 152
x-wasm-outbound-links:
- https://developers.cloudflare.com/d1/best-practices/local-development/
- https://developers.cloudflare.com/workers/languages/rust/
x-wasm-backlinks:
- source: cloudflare/index.md
  id: null
  line: 9
- source: cloudflare/release-and-observe.md
  id: 34f59b53-c97a-4d1d-b768-80f81f63c3f7
  line: 8
- source: cloudflare/rust-worker.md
  id: 2d96e21f-3eeb-4669-88da-fe0ef9f2ade2
  line: 12
---

# Verify D1 persistence from a complete Rust Worker

Extend the [complete Rust Worker build](rust-worker.md) with the `worker` crate's D1 feature and a Wrangler D1 binding named `DB`. Use a local database for the fixture. [^rust] [^local]

1. Apply `migrations/0001_records.sql` with `wrangler d1 migrations apply wasm-engineering-local --local --persist-to "$state"`. Start local workerd with the same `--persist-to` directory. [^local]
2. Bind the route key and record value as SQL parameters. Validate the request before issuing the upsert. Read records through the same binding.
3. Write and read a record, send malformed JSON for the same key and re-read the original, then write two distinct keys concurrently. Restart workerd with the same state directory and verify all three records. A fresh directory starts a new local database. [^local]

The fixture lives in `examples/rust-worker-d1` and uses `PUT /records/:key` and `GET /records/:key`. Run `python3 tools/worker_scenarios.py rust-worker-d1 .cache/receipts --install` from the skill root. The runner applies the migration and manages the disposable state directory. Its receipt covers local persistence and request isolation.

For a version switch that keeps the database state, use the [release and rollback rehearsal](release-and-observe.md).

[^local]: [D1 local development](https://developers.cloudflare.com/d1/best-practices/local-development/)
[^rust]: [Rust Workers](https://developers.cloudflare.com/workers/languages/rust/)
