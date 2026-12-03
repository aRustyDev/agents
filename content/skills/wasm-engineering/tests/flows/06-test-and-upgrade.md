# 06 · Test correctness, compatibility, and upgrades

Run positive and negative cases across named settings. Keep the build, runtime, and behavior verdicts independently useful.

## Assessed coverage

| Host and artifact | Grade | Evidence |
| --- | --- | --- |
| Local workerd, Rust module and generated Rust Worker bundles | R | Two Wrangler releases and the legacy registry ran both fixtures. A mismatched package returned HTTP 422. [Upgrade guide](../../docs/refs/cloudflare/compatibility-upgrades.md) · [Receipt](../../reports/worker-p0/worker-compat.json) |
| Chromium, Bun, Wasmtime and Node/jco, secondary smoke artifacts | R | The browser exercises both header modes, Bun source and emitted sidecar, and component composition accepts and rejects the respective providers. These are version-pinned checks. [Fixtures](../../examples/secondary-hosts/README.md) · [Composition receipt](../../reports/secondary-hosts/component-compose.json) |
| Workers, Go and TinyGo core with JS glue | P | Pinned smoke tests exist. A compiler/glue/Wrangler upgrade matrix for these guests is missing. [Primary receipts](../../reports/README.md#workflow-tests) |
| Hosted Workers, staged upgrade | G | Published host procedures and a staged validation plan are routed from the release guidance. [Release guide](../../docs/refs/cloudflare/release-and-observe.md) |

## Test

Ask to upgrade Wrangler in a project that mixes a Rust library and a full Rust Worker. Run the [matrix example](../../examples/worker-compat/README.md), corroborate the effective compatibility configuration for each row, and check success alongside the deliberately mismatched glue. Record the emitted package and runtime verdict for all cases, including unavailable or bypassed cases. For a secondary host run its smoke lane before and after a proposed upgrade and preserve both receipts.

## Scoring

Pass when every claimed compatible configuration has a positive observation and the deliberately broken configuration fails for the intended reason. For an upgrade verdict, require a baseline and candidate pair. A single-version smoke supports only that version.

## Gaps and overlaps

Secondary runtime upgrade matrices and hosted compatibility-date upgrades lack recorded evidence. Flow [02](02-build-and-package.md) covers clean-build repeatability, and Flow [10](10-release-and-recover.md) covers staged rollout and rollback.
