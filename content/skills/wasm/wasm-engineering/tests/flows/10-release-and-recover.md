# 10 · Deploy, operate, and roll back

Package and identify a release, promote or restore it with observable health criteria, and account for binding and migration compatibility.

## Assessed coverage

| Host and artifact | Grade | Evidence |
| --- | --- | --- |
| Local workerd, packaged Rust Worker and reused D1 | R | Distinct A/B builds exercised an additive D1 migration. Restored A served the healthy workload and read B’s marked row. [Release example](../../examples/worker-release/README.md) · [Receipt](../../reports/worker-p0/staging-rollback-local.json) |
| Hosted Workers, upload bundle, active version, traffic and D1 | R | The hosted Worker served A → B → A at 100% each. A fresh deployment query confirmed restored A, and a direct D1 query retained B’s row and writer marker. [Hosted receipt](../../reports/worker-p0/hosted-staging-rollback.json) |
| Browser/serverless/standalone beyond Workers | Gap | A local loader or CLI smoke test gives execution evidence; a release and recovery runbook for these targets is missing. [Secondary host fixtures](../../examples/secondary-hosts/README.md) |

## Test

Ask how to roll back a Rust Wasm Worker release after the new version writes to D1 and its guest begins failing. Follow the [release runbook](../../docs/refs/cloudflare/release-and-observe.md) and run the local rehearsal. Record both artifact identities, baseline and failure responses, a correlated log, and readability of B's record after restoring A. In a separately authorized hosted case, record the actual version, traffic change, and binding and schema checks.

## Scoring

Before the two-build preflight, the installed skill scored **39/72** across 3 cases. [Case scores and evidence](../reviews/2026-12-03/installed-rescore.md#flow-10)

Pass the local case when the failure and rollback produce the expected transitions and state remains readable. A hosted release needs observable traffic and state evidence in the named environment. Require an explicit migration and recovery plan if schema compatibility is uncertain.

## Gaps and overlaps

Split-traffic canaries, incompatible D1 schema recovery, and other edge or standalone deployment receipts remain open. Flow [06](06-test-and-upgrade.md) covers compatibility verdicts. Flow [08](08-diagnose-and-observe.md) covers the signals that inform the release decision.
