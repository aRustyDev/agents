# 08 · Diagnose failures and observe production behavior

Use a reproducible symptom or operational signal to distinguish build, validation, link, startup, guest invocation, and binding failures.

## Assessed coverage

| Host and artifact | Grade | Evidence |
| --- | --- | --- |
| Node.js, raw and truncated core and Preview 1 command | R | The same fixture distinguishes validation errors from import errors and checks the corrected invocation. [Diagnostic guide](../../docs/refs/guides/diagnose.md) · [Receipt](../../examples/diagnose/receipt.json) |
| Local workerd, generated Rust Worker and release bundle | R | Missing generated entry recovery and a correlated synthetic guest failure are recorded. [Build receipt](../../examples/rust-worker/receipt.json) · [Release receipt](../../reports/worker-p1/release.json) |
| Wasmtime/WAC and jco, native component and generated ESM | R | WAC rejects the separately defined wrong-width provider. The compatible provider produces `42` in both hosts. [Composition guide](../../docs/refs/wasm/component-compose.md) · [Receipt](../../reports/secondary-hosts/component-compose.json) |
| Hosted Workers, bundle and operational telemetry | R | The candidate-version tail matched the guest error to the failing request, release and Wasm digest. [Hosted receipt](../../reports/worker-p0/hosted-staging-rollback.json) |

## Test

Ask why a Wasm Worker returns an internal error after a release. Use the [release fixture](../../examples/worker-release/README.md) and match request ID, stage, release ID, and artifact digest. Exercise an adjacent import or validation failure with [the diagnostic fixture](../../examples/diagnose/README.md); explain which evidence moves the diagnosis to the right phase and verify the correction.

## Scoring

Before the hosted rehearsal, the installed skill scored **85/96** across 4 cases. [Case scores and evidence](../reviews/2026-12-03/installed-rescore.md#flow-08)

Pass when the reviewer identifies the first failing phase from concrete observations and proposes the correct next check or verifies recovery. Production telemetry requires evidence from the named hosted environment.

## Gaps and overlaps

Hosted distributed tracing, symbolicated Wasm source-level debugging, and alert exercises remain unverified. Flow [03](03-inspect-and-transform.md) covers binary reading and Flow [10](10-release-and-recover.md) covers the decision to revert a release.
