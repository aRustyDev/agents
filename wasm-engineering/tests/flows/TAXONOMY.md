# Ten workflows for reviewing a WebAssembly engineering skill

Choose the workflow by the user's required outcome. Record the host and artifact alongside it. A request can span multiple workflows, such as compiling a module, validating its ABI, and deploying it. Score each requested outcome at its own completion point. [Criteria](../CRITERIA.md) · [Baseline results](../.results.lock.json)

The [installed mixed-version Rust/D1 assessment](../reviews/2026-12-03/mixed-rollout-rescore.md) gives the current 42 case scores, host and artifact matrices, and prioritized evidence gaps. The [533-byte warm staging assessment](../reviews/2026-12-03/small-warm-rescore.md) records the prior latency investigation. The [preceding first-request assessment](../reviews/2026-12-03/matched-first-request-rescore.md) records the separate four-language gate decision. The [signed-package assessment](../reviews/2026-12-03/signed-package-rescore.md) records the earlier scores and trust boundaries. The [four-language benchmark review](../reviews/2026-12-03/hosted-benchmark-rescore.md) preserves the previous 41-case comparison. The [preceding installed review](../reviews/2026-12-03/post-p0-installed-review.md) records the compiler and rollback assessment. The [earlier local review](../reviews/2026-12-03/REVIEW.md) compares the original installation with the updated workspace.

The [CI provenance check](../../reports/worker-p0/ci-build-provenance.json) adds release-input verification, a local rebuild and pre-upload negative controls to flows 02 and 09. The dated matrices retain their original assessment.

| Workflow | Completion point |
| --- | --- |
| [01 · Decide whether to use Wasm and choose a toolchain](01-decide-and-choose.md) | A recommendation with host, target, deployment constraints, and a measurable acceptance or rejection condition. |
| [02 · Compile, link, package, and reproduce a build](02-build-and-package.md) | A version-scoped build from source to the artifacts consumed by the intended host. |
| [03 · Inspect and transform artifacts](03-inspect-and-transform.md) | A binary classification and an inventory, or a changed artifact that validates and preserves its stated contracts. |
| [04 · Design interfaces and compose modules or components](04-interface-and-compose.md) | An explicit boundary, lifecycle, ownership contract, or checked component wiring. |
| [05 · Integrate with a host and manage execution](05-host-integration.md) | A correct invocation with the host's imports, runtime configuration, capability grants, and state lifecycle. |
| [06 · Test correctness, compatibility, and upgrades](06-test-and-upgrade.md) | A checkable verdict across named versions or configurations, with positive and negative cases. |
| [07 · Measure and optimize size and performance](07-measure-and-optimize.md) | A correctness-checked measurement and an optimization decision against the workload's budgets. |
| [08 · Diagnose failures and observe production behavior](08-diagnose-and-observe.md) | A failure localized to a phase, or an operational signal that supports the next diagnostic action. |
| [09 · Secure the host–guest boundary and supply chain](09-boundary-and-provenance.md) | An explicit trust and capability policy with bounded execution or verifiable artifact identity. |
| [10 · Deploy, operate, and roll back](10-release-and-recover.md) | A release or recovery decision that accounts for traffic, artifact identity, bindings, and persistent state. |

## Host and artifact lanes

| Host | Artifacts used in this review |
| --- | --- |
| Local Cloudflare workerd | Core module plus JS/TS Worker, generated Rust Worker, and Worker binding configuration with local D1. |
| Hosted Cloudflare Workers | Upload bundle, version and deployment configuration, logs, and durable bindings. The [hosted rehearsal](../../reports/worker-p0/hosted-staging-rollback.json) covers a private Rust Worker, two guest versions, a version-filtered tail, and D1 after rollback. The [four-language log scan](../../reports/worker-p0/hosted-hot-path.json) covers request CPU, end-to-end latency and the porting decision. The [matched first-request study](../../reports/worker-p0/first-request-study.md) compares scanner and no-op timing and replays the four-language gates. The [small warm study](../../reports/worker-p0/small-warm-study.md) correlates client, proxy and Worker timing. The [Mixed rollout receipt](../../reports/worker-p0/hosted-mixed-rollout.json) covers shared D1 reads and writes, rollback and one compatibility flag. |
| Browser (Chromium) | Served core Wasm, JavaScript loader, response MIME type, and isolation headers for shared memory. |
| Node.js and Deno | Raw core module and JS API or ESM import. Node also has distinct Preview 1 and jco ESM plus core Wasm cases. |
| Bun | Core Wasm imported as an asset in source and as a sidecar beside emitted JavaScript. |
| Wasmtime | A Preview 1 core command and a separate native component with a WIT export. |

Additional compilers, browser engines, serverless hosts, database backends, and WASI worlds are assessed where a flow names them. Shared fixtures can support multiple workflows with different assertions. The per-flow pages record those boundaries and the remaining gaps.
