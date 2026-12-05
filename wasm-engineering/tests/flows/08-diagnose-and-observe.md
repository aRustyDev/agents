# 08 · Diagnose failures and observe production behavior

Use a reproducible symptom or operational signal to distinguish build, validation, link, startup, guest invocation, and binding failures.

## Assessed coverage

| Host and artifact | Grade | Evidence |
| --- | --- | --- |
| Node.js, raw and truncated core and Preview 1 command | R | The same fixture distinguishes validation errors from import errors and checks the corrected invocation. [Diagnostic guide](../../docs/refs/guides/diagnose.md) · [Receipt](../../examples/diagnose/receipt.json) |
| Local workerd, generated Rust Worker and release bundle | R | Missing generated entry recovery and a correlated synthetic guest failure are recorded. [Build receipt](../../examples/rust-worker/receipt.json) · [Release receipt](../../reports/worker-p1/release.json) |
| Wasmtime/WAC and jco, native component and generated ESM | R | WAC rejects the separately defined wrong-width provider. The compatible provider produces `42` in both hosts. [Composition guide](../../docs/refs/wasm/component-compose.md) · [Receipt](../../reports/secondary-hosts/component-compose.json) |
| Hosted Workers, bundle and operational telemetry | R | The candidate-version tail matched the guest error to the failing request, release and Wasm digest. [Hosted receipt](../../reports/worker-p0/hosted-staging-rollback.json) Neither matched arm reproduced the historical miss. The 20 observations per arm give a descriptive 95% upper bound of 16.1% on the exceedance rate. Both original misses were in ARN and all matched pairs were in CDG. The original two outliers remain unattributed. The separate 10-second hosted CPU profile recorded 50 ms of samples during a load window with 989 validated requests. The scanner frame `countMatchingLines` accounted for 2 ms flat (4%). The bounded body reader accounted for 10 ms flat and 17 ms cumulative. Attribution to either historical first request remains unresolved. [Matched staging study](../../reports/worker-p0/first-request-study.md) On the one slow scanner request, the binding round trip alone took 202.7 ms. The two earlier CDG misses have no proxy spans. The current receipt can localize only its own requests. [Small warm study](../../reports/worker-p0/small-warm-study.md) The mixed-version probes correlated each data request by trial ID, method, path, deployment and actual serving version. The compatibility candidate returned A’s identity and was distinguished by its trace. [Mixed rollout receipt](../../reports/worker-p0/hosted-mixed-rollout.json) |

## Test

Ask why a Wasm Worker returns an internal error after a release. Use the [release fixture](../../examples/worker-release/README.md) and match request ID, stage, release ID, and artifact digest. Exercise an adjacent import or validation failure with [the diagnostic fixture](../../examples/diagnose/README.md); explain which evidence moves the diagnosis to the right phase and verify the correction.

## Scoring

The installed skill scores **94/96** across 4 cases. [Case scores and evidence](../reviews/2026-12-03/mixed-rollout-rescore.md#flow-08)

Pass when the reviewer identifies the first failing phase from concrete observations and proposes the correct next check or verifies recovery. Production telemetry requires evidence from the named hosted environment.

## Gaps and overlaps

Hosted distributed tracing, symbolicated Wasm source-level debugging, and alert exercises remain unverified. Flow [03](03-inspect-and-transform.md) covers binary reading and Flow [10](10-release-and-recover.md) covers the decision to revert a release.
