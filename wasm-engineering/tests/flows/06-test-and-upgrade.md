# 06 · Test correctness, compatibility, and upgrades

Run positive and negative cases across named settings. Keep the build, runtime, and behavior verdicts independently useful.

## Assessed coverage

| Host and artifact | Grade | Evidence |
| --- | --- | --- |
| Local workerd, Rust module and generated Rust Worker bundles | R | Two Wrangler releases and the legacy registry ran both fixtures. A mismatched package returned HTTP 422. [Upgrade guide](../../docs/refs/cloudflare/compatibility-upgrades.md) · [Receipt](../../reports/worker-p0/worker-compat.json) |
| Chromium, Bun, Wasmtime and Node/jco, secondary smoke artifacts | R | The browser exercises both header modes, Bun source and emitted sidecar, and component composition accepts and rejects the respective providers. These are version-pinned checks. [Fixtures](../../examples/secondary-hosts/README.md) · [Composition receipt](../../reports/secondary-hosts/component-compose.json) |
| Local workerd, Go and TinyGo core with JS glue | R | Four compiler/glue pairs ran on two Wrangler versions. Each served three correct requests. Both cross-family swaps failed at instantiation. [Matrix](../../reports/worker-p0/go-upgrades.json) · [Reproduction](../../examples/worker-compat/README.md) |
| Hosted Workers, staged upgrade | R | The two guest versions were each activated at 100% with the same compatibility date and flags. The candidate failed its controlled workload and restoring the original version recovered it. [Hosted receipt](../../reports/worker-p0/hosted-staging-rollback.json) With package bytes, date and bindings fixed, A and its legacy_module_registry candidate each returned 200 for identity and D1 lookup and 400 for an invalid write. [Mixed rollout receipt](../../reports/worker-p0/hosted-mixed-rollout.json) |

## Test

Ask to upgrade Wrangler in a project that mixes a Rust library and a full Rust Worker. Run the [matrix example](../../examples/worker-compat/README.md), corroborate the effective compatibility configuration for each row, and check success alongside the deliberately mismatched glue. Record the emitted package and runtime verdict for all cases, including unavailable or bypassed cases. For a secondary host run its smoke lane before and after a proposed upgrade and preserve both receipts.

## Scoring

The installed skill scores **93/96** across 4 cases. [Case scores and evidence](../reviews/2026-12-03/mixed-rollout-rescore.md#flow-06)

Pass when every claimed compatible configuration has a positive observation and the deliberately broken configuration fails for the intended reason. For an upgrade verdict, require a baseline and candidate pair. A single-version smoke supports only that version.

## Gaps and overlaps

Secondary runtime upgrade matrices and hosted compatibility-date upgrades lack recorded evidence. Flow [02](02-build-and-package.md) covers clean-build repeatability, and Flow [10](10-release-and-recover.md) covers staged rollout and rollback.
