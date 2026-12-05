---
name: wasm-deploy
description: Decide whether to release, hold, or roll back a Cloudflare Worker with Wasm. Use for Wasm canaries, release-specific guest failures, and Rust Worker rollback after a newer release wrote to D1.
---

# Release and recover Wasm Workers

Open the [release and observability guide](docs/refs/cloudflare/release-and-observe.md). For a newer Rust release that wrote to D1, use the distinct guest builds in the [two-build rehearsal](assets/examples/worker-release/README.md). Read the [D1 workflow](docs/refs/cloudflare/rust-worker-d1.md) for migration, binding, or persistence details. Route single-build host wiring and restart verification to `wasm-integration` and routine environment promotion to `cloudflare-workers-release`.

## Establish release identity and state

- Match the previous and candidate Worker version IDs to the actual bundled Wasm and JS/glue hashes, entry point, source revision, compiler, runtime, target and binary format. Record compatibility date, flags, module rules, binding names and resource identities, and migration history. Inspect the upload bundle with the [compatibility workflow](docs/refs/cloudflare/compatibility-upgrades.md). Keep symbols and source maps with the matching artifacts.
- Record the active deployment and traffic shares, the known-good target and whether it is still deployable, the current schema, and the proposed migration. Verify real resource bindings in the intended environment. Rehearse A and B on a disposable copy of representative state, including data written by B for A to read after rollback.
- For a traffic split, test A and B writing distinct records and both reading both records against the expanded schema. Confirm each request's serving version through a trace or version-aware response. For a rename, drop, type change, or writer incompatibility, stop before migration or traffic changes until a compatible path or an isolated recovery rehearsal exists.

## Make the traffic decision

Before shifting traffic, agree on each step's observation window and minimum probe or request count. Establish the baseline and rollout stop thresholds for initialization and guest errors, workload correctness, latency or CPU, and binding reads and writes. Correlate failures with request ID, Worker version, artifact digest, and execution stage. Hold at the current traffic split while volume or telemetry is insufficient. Pause progression when identity, binding, state compatibility, or a health threshold fails.

For an authorized rollback, restore the verified A version if it can serve the current state. Read back actual traffic after propagation, probe the workload and serving identity, then read B's record through A and confirm it with an independent state query when available. Worker rollback changes the serving deployment. Treat database recovery as a separate decision with its own checkpoint, effect on newer writes, and verification.

## Hand off to the operator

Give the operator A and B package identities, deployment and traffic history, the binding-to-resource mapping, applied migrations, and versioned probe evidence. Include the exact read and write checks, B's record key and expected value, the health thresholds and stop reason, and the rollback receipt. Ask the operator to identify the restored bytes and read B's record through verified A on the same state. Label local workerd execution, hosted readback, and historical replay by scope.
