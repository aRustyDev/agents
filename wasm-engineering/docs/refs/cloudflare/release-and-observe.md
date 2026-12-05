---
type: Workflow
title: Rehearse a Wasm Worker release and rollback
description: Correlate a guest failure with its release and artifact, then rehearse restoring a known-good version.
tags:
- cloudflare-workers
- deployment
- observability
- rollback
- wasm
status: stable
x-wasm-stage: distilled
sources:
- resource: https://developers.cloudflare.com/workers/versions-and-deployments/
  id: versions
- resource: https://developers.cloudflare.com/workers/versions-and-deployments/rollbacks/
  id: rollback
- resource: https://developers.cloudflare.com/workers/observability/logs/workers-logs/
  id: logs
- resource: https://developers.cloudflare.com/workers/observability/dev-tools/cpu-usage/
  id: profile
- resource: urn:wasm-engineering:receipts:staging-rollback-local
  id: local
- resource: urn:wasm-engineering:receipts:hosted-staging-rollback
  id: hosted
- resource: urn:wasm-engineering:receipts:hosted-mixed-rollout
  id: mixed
- resource: https://developers.cloudflare.com/workers/versions-and-deployments/version-overrides/
  id: overrides
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T15:27:40+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
verified:
- by: process:worker-p1-release-local-workerd
  at: '2026-12-03T15:33:29+00:00'
- by: process:staging-rollback-local
  at: '2026-12-03T17:13:54+00:00'
- by: process:hosted-staging-rollback
  at: '2026-12-03T18:07:12+00:00'
- by: process:mixed-rust-d1-offline-replay
  at: '2026-12-03T23:50:49+00:00'
x-wasm-id: 34f59b53-c97a-4d1d-b768-80f81f63c3f7
id: 34f59b53-c97a-4d1d-b768-80f81f63c3f7
x-wasm-word-count: 658
x-wasm-outbound-links:
- https://developers.cloudflare.com/workers/versions-and-deployments/
- https://developers.cloudflare.com/workers/versions-and-deployments/rollbacks/
- https://developers.cloudflare.com/workers/observability/logs/workers-logs/
- https://developers.cloudflare.com/workers/observability/dev-tools/cpu-usage/
- https://developers.cloudflare.com/workers/versions-and-deployments/version-overrides/
x-wasm-backlinks:
- source: cloudflare/index.md
  id: null
  line: 10
- source: cloudflare/rust-worker-d1.md
  id: 719a5a2e-c1c6-4181-a43f-2d898da74916
  line: 12
---

# Rehearse a Wasm Worker release and rollback

Record the release label, Worker version ID, packaged Wasm digest, emitted loader, compatibility settings, and bindings. Use the [compatibility workflow](compatibility-upgrades.md) to check the upload bundle before switching traffic. Keep the bundle and any source maps or guest symbols together so you can identify the files that produced an incident. [^versions] [^logs]

## Rehearse locally

Run `python3 tools/worker_p1.py release .cache/p1-receipts --install` from the skill root. The rehearsal uses the [Rust Worker with local D1](rust-worker-d1.md) with two opt-in configurations. The runner dry-runs both packages, then restarts local workerd in the sequence A → B → A. Both configurations point at the same Wasm bytes and persistence directory.

A serves a healthy workload. B emits a synthetic Rust guest error and logs the request ID, release label, artifact digest, error code, and execution stage. The runner correlates the log with the response and verifies that a record written on B is readable after restoring A. The fixture enables the rehearsal routes only when its release variables are configured.

## Apply the workflow to authorized staging

1. Enable Workers Logs for the staging environment. Start with a sampling rate that can capture the controlled rehearsal request. Use a low-cardinality event type, an error code, and a request ID. Keep request payloads and secrets out of logs. [^logs]
2. Record the known-good version ID. Select the intended Worker environment explicitly, upload the candidate with `wrangler versions upload`, verify the candidate, and use `wrangler versions deploy` to promote it. Probe the active version and correlate its failure by request ID and artifact digest. [^versions]
3. For a bad release, run `wrangler rollback <known-good-version-id>` against that Worker. Verify traffic serves the intended version, retry the failing request, and check state and asset compatibility. D1 recovery and migration compatibility are separate from Worker version rollback. [^rollback] [^versions]
4. Use the Worker logs for failure correlation and a CPU profile for cost attribution. JavaScript source maps and Wasm guest symbols need the artifacts from the relevant build. [^logs] [^profile]

The acceptance receipt covers local workerd, loopback HTTP, logs, and local D1. The hosted procedure follows Cloudflare's documented version and traffic controls.

## Test a rollback across a D1 migration

Use the two-build procedure in `examples/worker-release/README.md`. Run `tools/staging_rollback.py local` first. A and B have distinct Wasm digests. B adds a nullable column and writes a marked row. Restoring A must recover the workload and read B's row while a direct D1 query still finds the marker. See `reports/worker-p0/staging-rollback-local.json` for the local observations. [^local]

Before staging, obtain approval for the named Worker, private service binding or protected hostname, D1 database, maintenance window and final active version. The staging command records actual version IDs, binding and traffic settings, a version-filtered tail event and the recovered row. Stop for a database recovery decision before any incompatible migration. Check the active deployment and the retained record independently after the final traffic switch. [^versions] [^rollback]

The December 3, 2026 staging run used a private service binding. Both releases used the same D1 binding and compatibility date. The version-filtered tail identified B’s failing request. Restored A returned HTTP 200 and read the row written by B. The subsequent deployment and SQL queries confirmed A at 100%, both migrations present, and the row marked with B as its writer. [^hosted]

## Serving two Rust versions against one D1

Use the mixed-version procedure in `examples/worker-release/README.md` when A and B must read and write the same database during a partial rollout. Check the persisted schema before moving traffic. During the split, include a unique trial ID on each probe and verify the actual serving version from its trace. A service-binding version override requests a release that belongs to the active deployment. The trace confirms which release handled the operation. [^overrides] [^mixed]

In the December 3 staging rehearsal, A and B each had 50% of traffic. Each wrote one synthetic row and each read both rows. After A returned to 100%, A read both values and a separate D1 query confirmed the older writer's NULL marker and B's explicit marker. The additive schema and original D1 row were already present at the start. A renamed value column triggered the stop in disposable local D1. The hosted database retained its expanded schema. [^mixed]


[^hosted]: Hosted run at `reports/worker-p0/hosted-staging-rollback.json` and independent readback at `reports/worker-p0/staging-provision.json`.
[^local]: Local execution receipt at `reports/worker-p0/staging-rollback-local.json`.
[^versions]: [Workers versions and deployments](https://developers.cloudflare.com/workers/versions-and-deployments/)
[^rollback]: [Workers rollbacks](https://developers.cloudflare.com/workers/versions-and-deployments/rollbacks/)
[^logs]: [Workers Logs](https://developers.cloudflare.com/workers/observability/logs/workers-logs/)
[^profile]: [Workers CPU profiling](https://developers.cloudflare.com/workers/observability/dev-tools/cpu-usage/)

[^mixed]: Hosted deployments, request traces, D1 readbacks and disposable schema control in `reports/worker-p0/hosted-mixed-rollout.json`.
[^overrides]: [Cloudflare version overrides for service bindings](https://developers.cloudflare.com/workers/versions-and-deployments/version-overrides/)
