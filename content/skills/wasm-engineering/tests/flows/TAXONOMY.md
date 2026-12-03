# Ten workflows for reviewing a WebAssembly engineering skill

Choose the workflow by the user's required outcome. Record the host and artifact alongside it. A request can span multiple workflows, such as compiling a module, validating its ABI, and deploying it. Score each requested outcome at its own completion point. [Criteria](../CRITERIA.md) · [Baseline results](../.results.lock.json)

For the current scores and prioritized gaps by host and artifact, see the [installed assessment](../reviews/2026-12-03/installed-rescore.md). The [earlier local review](../reviews/2026-12-03/REVIEW.md) compares the original installation with the updated workspace.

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
| Hosted Cloudflare Workers | Upload bundle, version and deployment configuration, logs, and durable bindings. The [hosted rehearsal](../../reports/worker-p0/hosted-staging-rollback.json) covers a private Rust Worker, two guest versions, a version-filtered tail, and D1 after rollback. |
| Browser (Chromium) | Served core Wasm, JavaScript loader, response MIME type, and isolation headers for shared memory. |
| Node.js and Deno | Raw core module and JS API or ESM import. Node also has distinct Preview 1 and jco ESM plus core Wasm cases. |
| Bun | Core Wasm imported as an asset in source and as a sidecar beside emitted JavaScript. |
| Wasmtime | A Preview 1 core command and a separate native component with a WIT export. |

Additional compilers, browser engines, serverless hosts, database backends, and WASI worlds are assessed where a flow names them. Shared fixtures can support multiple workflows with different assertions. The per-flow pages record those boundaries and the remaining gaps.
