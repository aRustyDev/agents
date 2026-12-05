# Installed workflow review after the signed staging upload

**34 of 42 cases have recorded execution evidence**, including all seven cases scoped to hosted Workers. The installed skill earns **854/1008 (84.7%)**. The security workflow now scores the signed final package and the upstream build chain separately. The staged package earns 23/24. Independent build provenance earns 6/24. [Scoring criteria](../../CRITERIA.md) · [Previous installed review](hosted-benchmark-rescore.md) · [Installed input hashes](signed-package-inputs.json)

The previous review awarded their combined case 14/24, counted once in its total of 839/984 (85.3%). The other 40 cases earned 825/960 in both assessments. The extra 24 possible points account for the lower overall percentage alongside stronger execution evidence. Recorded coverage advanced from 33/41 to 34/42.

## Signed package evidence

The accepted manifest covers the JS entry, wasm-bindgen glue and Rust core module separately. Version 20 on the dedicated staging Worker returned the expected module names, types, byte lengths and SHA-256 digests. Its tag matched the signed manifest digest `cc81562bc954e7684a8013336ad23c00f09593a6d6fcfe3957a9c1858e640c4e`. The signed build used rustc 1.100.1 targeting `wasm32-unknown-unknown`, wasm-bindgen 0.2.130 and compatibility date 2026-12-01. The hosted engine revision is unreported. [Signed inventory](../../../examples/worker-security/signed/manifest.json) · [Detached CMS signature](../../../examples/worker-security/signed/manifest.p7s) · [Version 20 readback](../../../reports/worker-p0/signed-staging-version.json)

This review replayed the recorded readback for version `88154ab8-aea9-4fff-8398-4493ab4bd3ae` and reran the five rejection checks locally. Changing any one of the three modules, changing the manifest, or presenting a valid signature from a second producer under the same issuer stopped before the transport connected. Restoring the approved bytes and signature passed. The original smoke receipt recorded HTTP 200 and `42` on workerd 1.20261129.1 with Wrangler 4.170.0. The earlier hosted deployment held 100% of traffic at both observations. [Control runner](../../../examples/worker-security/check_signed.py) · [Controls and local smoke](../../../reports/worker-p0/signed-package-controls.json) · [Staging traffic and artifact readback](../../../reports/worker-p0/signed-staging-version.json)

The trust evidence ends at the locally enrolled producer. The issuer and two fixture signers were created on the same machine. Independent CI identity, upstream material attestations, and enforcement on other upload paths remain open. [Trust boundary](../../../docs/refs/cloudflare/guest-capabilities.md) · [Reproduction and enrollment](../../../examples/worker-security/README.md)

## Workflow scores

R = recorded execution, G = actionable guidance, P = partial coverage, and Gap = an uncovered outcome. Each case has eight applicable criteria worth three points each. Fresh-chat observations below come from the earlier routing run.

| Workflow | Prior | Current | R / G / P / Gap |
| --- | --- | --- | --- |
| [01 · Decide whether to use Wasm and choose a toolchain](#flow-01) | 59/72 | 59/72 | 2 / 1 / 0 / 0 |
| [02 · Compile, link, package, and reproduce a build](#flow-02) | 88/96 | 88/96 | 4 / 0 / 0 / 0 |
| [03 · Inspect and transform artifacts](#flow-03) | 78/96 | 78/96 | 3 / 0 / 1 / 0 |
| [04 · Design interfaces and compose modules or components](#flow-04) | 63/72 | 63/72 | 2 / 1 / 0 / 0 |
| [05 · Integrate with a host and manage execution](#flow-05) | 175/192 | 175/192 | 8 / 0 / 0 / 0 |
| [06 · Test correctness, compatibility, and upgrades](#flow-06) | 92/96 | 92/96 | 4 / 0 / 0 / 0 |
| [07 · Measure and optimize size and performance](#flow-07) | 76/96 | 76/96 | 3 / 0 / 1 / 0 |
| [08 · Diagnose failures and observe production behavior](#flow-08) | 94/96 | 94/96 | 4 / 0 / 0 / 0 |
| [09 · Secure the host–guest boundary and supply chain](#flow-09) | 67/96 | 82/120 | 2 / 1 / 2 / 0 |
| [10 · Deploy, operate, and roll back](#flow-10) | 47/72 | 47/72 | 2 / 0 / 0 / 1 |
| **All ten** | 839/984 | 854/1008 | 34 / 3 / 4 / 1 |

## Criterion totals

| Criterion | Prior (41 cases) | Current (42 cases) |
| --- | --- | --- |
| Tooling | 104/123 | 106/126 |
| Contracts | 108/123 | 110/126 |
| Reachability | 112/123 | 114/126 |
| Discoverability | 93/123 | 94/126 |
| Examples | 106/123 | 108/126 |
| Runbooks | 108/123 | 110/126 |
| Recovery | 95/123 | 97/126 |
| Evidence | 113/123 | 115/126 |

The historical positive and nearby prompts matched 20/20 across 20 distinct fresh chats. The installed entry now adds a signed-upload cue to the same provenance guide. Removing that one addition reproduces the entry hash from the routing run. Its original third-party guest prompt tested import policy and package hashes. The 15 previously demonstrated case routes retain discovery credit. The signed-staging and upstream-attestation intents still need their own prompt controls. [Prompt text, guide reads and observations](d1-routing-selection.json)

## Host coverage matrix

Each case appears under each applicable host. WAC is a build context. Both the hosted and cross-host rows previously included the same combined case at 14/24. Each row now uses the score for its own assertion. Summing the hosts double-counts multi-host cases.

| Host or build context | Cases | Prior | Current | R / G / P / Gap | Discovery 3 |
| --- | --- | --- | --- | --- | --- |
| Bun | 3 | 63/72 | 63/72 | 3 / 0 / 0 / 0 | 0 |
| Chromium | 3 | 59/72 | 59/72 | 2 / 0 / 1 / 0 | 0 |
| Deno | 1 | 19/24 | 19/24 | 1 / 0 / 0 / 0 | 0 |
| JS runtimes | 3 | 38/72 | 38/72 | 0 / 2 / 1 / 0 | 0 |
| Node.js | 5 | 114/120 | 114/120 | 5 / 0 / 0 / 0 | 3 |
| Node.js via jco | 6 | 140/144 | 140/144 | 6 / 0 / 0 / 0 | 2 |
| WAC | 1 | 23/24 | 23/24 | 1 / 0 / 0 / 0 | 0 |
| Wasmtime | 9 | 183/216 | 183/216 | 7 / 1 / 1 / 0 | 3 |
| browser | 4 | 38/96 | 38/96 | 0 / 2 / 1 / 1 | 0 |
| cross-host build chain | 1 | 14/24 | 6/24 | 0 / 0 / 1 / 0 | 0 |
| hosted Workers | 7 | 152/168 | 161/168 | 7 / 0 / 0 / 0 | 1 |
| local workerd | 14 | 321/336 | 321/336 | 14 / 0 / 0 / 0 | 9 |
| multiple hosts | 1 | 10/24 | 10/24 | 0 / 0 / 1 / 0 | 0 |
| other serverless hosts | 1 | 0/24 | 0/24 | 0 / 0 / 0 / 1 | 0 |
| standalone Wasm hosts | 2 | 13/48 | 13/48 | 0 / 1 / 0 / 1 | 0 |

## Artifact coverage matrix

Each case has one primary artifact family. Guest and package policy now contains five cases. Within that family, the uploaded manifest, detached signature and version readback earn R at 23/24. The upstream dependency and CI producer attestation earns P at 6/24. Artifact rows sum to the overall result.

| Artifact family | Cases | Prior | Current | R / G / P / Gap | Discovery 3 |
| --- | --- | --- | --- | --- | --- |
| Component and bindings | 5 | 117/120 | 117/120 | 5 / 0 / 0 / 0 | 2 |
| Core and JS glue | 7 | 147/168 | 147/168 | 6 / 1 / 0 / 0 | 1 |
| Core binary transformation | 2 | 31/48 | 31/48 | 1 / 0 / 1 / 0 | 0 |
| Guest and package policy | 5 | 67/96 | 82/120 | 2 / 1 / 2 / 0 | 1 |
| Inspection inputs | 2 | 48/48 | 48/48 | 2 / 0 / 0 / 0 | 2 |
| JS bundle and Wasm sidecar | 1 | 19/24 | 19/24 | 1 / 0 / 0 / 0 | 0 |
| Multi-host smoke suite | 1 | 23/24 | 23/24 | 1 / 0 / 0 / 0 | 0 |
| Other release package | 1 | 0/24 | 0/24 | 0 / 0 / 0 / 1 | 0 |
| Performance measurements | 5 | 99/120 | 99/120 | 4 / 0 / 1 / 0 | 3 |
| Target or host decision | 1 | 13/24 | 13/24 | 0 / 1 / 0 / 0 | 0 |
| WASI command | 2 | 42/48 | 42/48 | 2 / 0 / 0 / 0 | 1 |
| Worker and D1 | 2 | 48/48 | 48/48 | 2 / 0 / 0 / 0 | 2 |
| Worker deployment and telemetry | 4 | 92/96 | 92/96 | 4 / 0 / 0 / 0 | 1 |
| Worker package | 4 | 93/96 | 93/96 | 4 / 0 / 0 / 0 | 2 |

## Remaining gaps in priority order

The scoped signed-upload P0 is closed. The next P0 addresses a measured Workers budget miss. The highest release risk is mixed-version traffic against D1. Release and recovery beyond Workers is the only case graded Gap.

**1. P0 · Explain the JavaScript first-request budget miss** (01.1, 01.2, 07.2, 07.3, 08.4). Two of four first JS scans exceeded the declared 500 ms budget. The slowest occurred on the 24th scan on its isolate. The hosted CPU profile sampled one idle frame. The baseline still misses a user-facing requirement and the cause would change the porting decision. Predeclare sample size, thresholds and uncertainty reporting. On the same staging path, interleave the scanner with a matched no-op. Preserve first and warm cohorts, isolate ordinal, location, version, client latency and request CPU. Test whether the excess follows the scanner or the request path. Obtain a workload frame or document unresolved attribution. Reapply the frozen port gates to comparable data.

**2. P1 · Exercise a hosted compatibility change and a partial D1 rollout** (05.7, 06.4, 08.4, 10.2). The rollback receipt used an additive D1 schema and 100% traffic per version. The signed upload was inactive. Mixed-version reads and writes and compatibility-date changes still lack a hosted verdict. Vary one compatibility date or flag with the package fixed and verify the oracle. Separately observe both Rust versions serving a partial rollout, exercise old and new readers and writers against the expanded D1 schema, restore traffic and verify retained rows. Exercise the incompatible-schema stop on a disposable database.

**3. P1 · Verify an independent CI producer and upstream dependency inputs** (02.2, 09.4, 09.5). Both fixture signers and the CA were generated on one machine. Package integrity is now demonstrated. The release operator still cannot establish which CI build produced an upstream input from the recorded materials. Build on a named CI workflow with independently managed credentials. Verify its attestation against a pinned issuer, repository and workflow, bind source revision and dependency digests to the exact final modules, then reject an unexpected builder and a missing or substituted material before upload. Preserve the verification inputs and decision.

**4. P1 · Prove a release and recovery on one secondary host** (10.3). This is the only lane graded Gap. Browser loading and component invocation receipts end before release and restoration. Serve two immutable JS/Wasm pairs on a local browser origin. Observe A, activate B, reject an intentionally mixed cached loader and guest, then restore A and verify the version pair and response. Keep other hosts open.

**5. P1 · Test enforced guest capabilities and resource limits** (09.2). The Wasmtime smoke test opens no directories. It supplies no denied filesystem operation or exhausted execution budget. Pin a Wasmtime host and guest. Record an allowed read with a preopen, a denied read without it, and the resulting stop on a configured fuel or memory limit. Verify the host accepts a subsequent healthy request.

**6. P2 · Exercise boundary ownership and component version evolution** (04.2, 04.3, 05.6). The Workers ABI example is exercised, while the secondary-host ownership and WIT cases are mostly scalar. Use a string or list plus an owned or borrowed resource. Verify cleanup on success and error in the JS and component hosts. Reject an incompatible provider version, then run a compatible replacement.

**7. P2 · Extend upgrade and target selection beyond the tested pins** (01.3, 05.4, 05.5b, 06.2, 06.3). The secondary suites test individual runtime versions. The Go/TinyGo matrix crosses each compiler and its matched glue with two Wrangler versions, and its negative controls cross language families. Choose one secondary runtime and test the same fixture before and after a version change. Record the target selection rule, tool versions and earliest divergent phase. For a Preview 2 claim, pin the world and demonstrate its declared imports in the target host. For Go/TinyGo, test same-family glue revisions in a fixed runtime and record the result.

**8. P2 · Verify binary rewrites and guest source-level diagnosis** (03.2, 03.4, 08.1, 08.2, 08.4). Existing evidence covers optimizer output and a request-correlated Rust error. A controlled instruction rewrite and a symbolicated guest failure still lack receipts. Make a small WAT edit on an owned fixture, compare imports and exports, validate both modules and run an equivalence oracle. Preserve the corresponding debug metadata and map a controlled guest failure to source.

**9. P2 · Measure secondary hosts and browser concurrency** (05.3, 07.4, 09.3). Browser isolation and fallback are covered. Thread execution and non-Workers request costs have separate acceptance conditions. Run real browser workers with shared memory, deterministic results, bounded concurrency and a fallback. On a named secondary runtime compare equivalent JS and Wasm workloads, preserving size, startup and steady-state measurements.

**10. P2 · Broaden build, binding and prompt coverage** (01.2, 02.1, 02.2, 05.1, 05.5b, 06.3, 10.2, 07.3, 09.4, 09.5). One build platform and a private D1-backed Rust Worker bound the portability claim. The earlier prompt set did not specifically target Go/TinyGo upgrades or a hosted staging rollback. Compare identical pinned builds in two clean build environments, or add a distinct binding with a failing write and a successful reopen. Add fresh positive/nearby pairs for Go/TinyGo upgrade selection and hosted rollback versus local restart before increasing discovery scores. Add a distinct hosted four-language choice versus a local JS/Rust benchmark prompt pair. Replay positive/nearby pairs for a signed staging package and an upstream attestation request on the current entry.

## Case scores and evidence

Each vector lists tooling, contracts, reachability, discoverability, examples, runbooks, recovery and evidence. A positive (+) or nearby (−) prompt tag identifies the historical observation credited to that case. The linked receipts record the original host and tool versions.

### Flow 01

**Decide whether to use Wasm and choose a toolchain.** The dated hosted comparison and the loopback Rust port still drive the adoption decision. Two first JS scans missed budget. The staged arithmetic package adds no performance observation. [Flow test and scoring instructions](../../flows/01-decide-and-choose.md)

| Case and host | Artifact | Grade and vector | Points | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 01.1 · local workerd | TypeScript baseline and Rust wasm32 core plus TypeScript | R · `3 3 3 3 3 3 2 3` | 23/24 | 01+ | The UTF-8 port decision uses a sampled CPU profile, two payload sizes and explicit end-to-end latency budgets.<br>[hot-path-port.md](../../../docs/refs/cloudflare/hot-path-port.md)<br>[worker-hot-path example](../../../examples/worker-hot-path/README.md)<br>[hot-path.json](receipts/hot-path.json) |
| 01.2 · hosted Workers | JS Worker and Rust, Go or TinyGo core with a TypeScript handler and compiler glue where required | R · `3 3 3 2 3 3 3 3` | 23/24 | — | Four pinned implementations returned equal results for the same bytes. Rust and TinyGo passed the absolute budgets. All three ports missed the required large-request CPU and latency improvements. JS exceeded the first-request limit. The decision applies to request-local guests on this service binding. A generated Rust handler is a separate architecture.<br>[hot-path-port.md](../../../docs/refs/cloudflare/hot-path-port.md)<br>[worker-hot-path example](../../../examples/worker-hot-path/README.md) · [protocol.json](../../../examples/worker-hot-path/hosted/protocol.json) · [hosted_hot_path.py](../../../tools/hosted_hot_path.py)<br>[hosted-hot-path.json](../../../reports/worker-p0/hosted-hot-path.json) · [hot-path-tail-attempt.json](../../../reports/worker-p0/hot-path-tail-attempt.json) |
| 01.3 · browser, JS runtimes, standalone Wasm hosts | core, WASI, or component target selection | G · `2 1 2 2 1 2 1 2` | 13/24 | — | Host and compiler selection tables give decision checks. The Node/Deno fixture covers one import-free core.<br>[hosts.md](../../../docs/refs/wasm/hosts.md) · [toolchains.md](../../../docs/refs/wasm/toolchains.md)<br>[js-host-probes.md](../../../docs/refs/wasm/refined/js-host-probes.md)<br>[js-host-probes.json](receipts/js-host-probes.json) |

### Flow 02

**Compile, link, package, and reproduce a build.** The signed-package acceptance records a clean, same-host Rust rebuild with byte-identical JS glue and Wasm. It corroborates the existing Rust package score. Reproduction on a second build host is still open. [Recorded rebuild evidence](../../.results.lock.json) · [Flow test and scoring instructions](../../flows/02-build-and-package.md)

| Case and host | Artifact | Grade and vector | Points | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 02.1 · local workerd | Go and TinyGo core modules and TypeScript glue | R · `3 3 3 2 3 3 2 3` | 22/24 | — | Both compiler versions for each language produced loaders and Wasm packages. The wrapper checks the distributed glue hash and packaged guest bytes across two Wrangler versions. Same-input clean rebuilds on independent build machines remain open.<br>[go-worker.md](../../../docs/refs/cloudflare/go-worker.md) · [tinygo-worker.md](../../../docs/refs/cloudflare/tinygo-worker.md) · [compatibility-upgrades.md](../../../docs/refs/cloudflare/compatibility-upgrades.md)<br>[go example](../../../examples/go/README.md) · [worker-compat example](../../../examples/worker-compat/README.md) · [go_upgrades.py](../../../tools/go_upgrades.py)<br>[go.json](receipts/go.json) · [tinygo.json](receipts/tinygo.json) · [go-upgrades.json](../../../reports/worker-p0/go-upgrades.json) |
| 02.2 · local workerd | Rust library and TypeScript, generated Rust Worker | R · `3 3 3 3 3 3 3 3` | 24/24 | 02+, 02- | Both sides of the pair distinguish Rust library glue from a generated Rust fetch entry. The clean-build matrix compares both packages. The signed fixture additionally records a clean local rebuild of the same generated glue and guest, with identical bytes. Independent build hosts remain open.<br>[compatibility-upgrades.md](../../../docs/refs/cloudflare/compatibility-upgrades.md) · [rust-module-worker.md](../../../docs/refs/cloudflare/rust-module-worker.md) · [rust-worker.md](../../../docs/refs/cloudflare/rust-worker.md)<br>[worker-compat example](../../../examples/worker-compat/README.md)<br>[worker-compat.json](receipts/worker-compat.json) · [signed-package-controls.json](../../../reports/worker-p0/signed-package-controls.json) |
| 02.3 · Bun | emitted JavaScript and hashed Wasm asset | R · `2 3 3 2 3 2 1 3` | 19/24 | — | Bun ran the source import and emitted bundle, and the sidecar bytes matched the input.<br>[browser-bun.md](../../../docs/refs/wasm/browser-bun.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[bun.json](receipts/bun.json) |
| 02.4 · Wasmtime, Node.js via jco | WAT/WIT sources, component binary, ESM and core modules | R · `3 3 3 2 3 3 3 3` | 23/24 | — | The component fixture builds native and jco artifacts. The composition prompt covered wiring and invoking the export, rather than reproducing the full packaging process.<br>[component-compose.md](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[component-compose.json](receipts/component-compose.json) |

### Flow 03

**Inspect and transform artifacts.** The staging readback checks byte identity. The recorded binary transformation remains the Binaryen comparison. An instruction-level rewrite with a behavior oracle still needs a fixture. [Flow test and scoring instructions](../../flows/03-inspect-and-transform.md)

| Case and host | Artifact | Grade and vector | Points | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 03.1 · Node.js | valid core, malformed core, WASI Preview 1 command | R · `3 3 3 3 3 3 3 3` | 24/24 | 03+ | The core-inspection request found the diagnostic guide whose Node fixture distinguishes malformed bytes from a missing callable and records the validation offset.<br>[diagnose.md](../../../docs/refs/guides/diagnose.md)<br>[diagnose example](../../../examples/diagnose/README.md)<br>[diagnose.json](receipts/diagnose.json) |
| 03.2 · local workerd | raw and Binaryen-transformed core module | R · `2 3 3 2 3 3 2 3` | 21/24 | — | The optimizer fixture compares contract inventories and checks responses. Cost measurement alone leaves the transform verification route untested.<br>[hot-path-port.md](../../../docs/refs/cloudflare/hot-path-port.md) · [measure.md](../../../docs/refs/guides/measure.md)<br>[worker-hot-path example](../../../examples/worker-hot-path/README.md)<br>[hot-path.json](receipts/hot-path.json) |
| 03.3 · Wasmtime, Node.js via jco | component binary and emitted core modules | R · `3 3 3 2 3 3 3 3` | 23/24 | — | The fixture checks the composed world and jco sidecar kinds. No prompt asks to inspect both representations.<br>[component-compose.md](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[component-compose.json](receipts/component-compose.json) |
| 03.4 · multiple hosts | arbitrary hand-edited Wasm binary | P · `1 1 2 1 1 1 1 2` | 10/24 | — | Binary structure and validation are documented. A hand-edited rewrite with behavioral and metadata checks is missing.<br>[diagnose.md](../../../docs/refs/guides/diagnose.md)<br>[diagnose example](../../../examples/diagnose/README.md)<br>[diagnose.json](receipts/diagnose.json) |

### Flow 04

**Design interfaces and compose modules or components.** The three signed modules demonstrate packaging. The ABI and WIT receipts supply the evidence for ownership, memory growth and component wiring. [Flow test and scoring instructions](../../flows/04-interface-and-compose.md)

| Case and host | Artifact | Grade and vector | Points | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 04.1 · local workerd | Rust core and TypeScript ABI | R · `3 3 3 3 3 3 3 3` | 24/24 | 04+ | The local ABI fixture exercises UTF-8 transfers, a stale view after memory growth, cleanup on error and overlapping requests.<br>[worker-abi.md](../../../docs/refs/cloudflare/worker-abi.md)<br>[worker-abi example](../../../examples/worker-abi/README.md)<br>[worker-abi.json](receipts/worker-abi.json) |
| 04.2 · Wasmtime, Node.js via jco | native component and ESM with core modules | R · `3 3 3 3 3 3 3 3` | 24/24 | 04- | The component side of the ABI/composition pair identifies WAC wiring and invocation in Wasmtime or Node. The fixture also rejects the wrong provider signature.<br>[component-compose.md](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[component-compose.json](receipts/component-compose.json) |
| 04.3 · browser, JS runtimes | core module and JS glue | G · `2 1 2 2 2 2 2 2` | 15/24 | — | Scalar imports and a view-growth probe cover part of this case. The generic ownership control gives no browser-specific ownership evidence.<br>[abi-memory.md](../../../docs/refs/wasm/design/abi-memory.md) · [hosts.md](../../../docs/refs/wasm/hosts.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md) · [js-host-probes.md](../../../docs/refs/wasm/refined/js-host-probes.md)<br>[browser.json](receipts/browser.json) · [bun.json](receipts/bun.json) · [js-host-probes.json](receipts/js-host-probes.json) |

### Flow 05

**Integrate with a host and manage execution.** The signed arithmetic Worker returned 42 locally. The hosted package check ended at an inactive version. Existing D1 and service-binding receipts supply the evidence for running hosted requests. [Flow test and scoring instructions](../../flows/05-host-integration.md)

| Case and host | Artifact | Grade and vector | Points | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 05.1 · local workerd | Go/TinyGo and Rust core with JS/TS, generated Rust Worker | R · `3 3 3 2 3 3 2 3` | 22/24 | — | The Go and TinyGo module fixtures served 24 correct requests across eight workerd configurations. The two cross-family swaps failed at instantiation. Earlier local Rust receipts cover the other artifacts in this case. Local workerd also returned 42 using the signed three-module arithmetic package.<br>[go-worker.md](../../../docs/refs/cloudflare/go-worker.md) · [rust-worker.md](../../../docs/refs/cloudflare/rust-worker.md) · [compatibility-upgrades.md](../../../docs/refs/cloudflare/compatibility-upgrades.md)<br>[go example](../../../examples/go/README.md) · [worker-compat example](../../../examples/worker-compat/README.md) · [go_upgrades.py](../../../tools/go_upgrades.py)<br>[go.json](receipts/go.json) · [go-upgrades.json](../../../reports/worker-p0/go-upgrades.json) · [signed-package-controls.json](../../../reports/worker-p0/signed-package-controls.json) |
| 05.2 · local workerd | generated Rust Worker and local D1 binding | R · `3 3 3 3 3 3 3 3` | 24/24 | 05+, 10- | The fixed-version local restart fixture preserved the row in D1 and rejected malformed writes. The hosted result separately covers switching Worker versions.<br>[rust-worker-d1.md](../../../docs/refs/cloudflare/rust-worker-d1.md)<br>[rust-worker-d1 example](../../../examples/rust-worker-d1/README.md)<br>[rust-worker-d1.json](receipts/rust-worker-d1.json) · [rust-worker-d1.json](../../../reports/worker-p0/regressions/rust-worker-d1.json) |
| 05.3 · Chromium, Bun | import-bearing core module and JS, with browser shared variant or bundled Bun asset | R · `2 3 3 2 3 3 2 3` | 21/24 | — | Chromium ran isolated and fallback streaming paths. Bun ran the source and packaged sidecar. Neither route was prompted.<br>[browser-bun.md](../../../docs/refs/wasm/browser-bun.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[browser.json](receipts/browser.json) · [bun.json](receipts/bun.json) |
| 05.4 · Node.js, Deno | import-free core module and JS/TS loader | R · `2 3 3 2 2 2 2 3` | 19/24 | — | Node loaded the core through two import paths. Deno type-checked and ran it. The core has no host imports.<br>[hosts.md](../../../docs/refs/wasm/hosts.md)<br>[js-host-probes.md](../../../docs/refs/wasm/refined/js-host-probes.md)<br>[js-host-probes.json](receipts/js-host-probes.json) |
| 05.5a · Node.js | WASI Preview 1 core command | R · `3 3 3 2 3 3 3 3` | 23/24 | — | Node linked the Preview 1 import and started the command. The standalone control explicitly named Wasmtime.<br>[diagnose.md](../../../docs/refs/guides/diagnose.md) · [hosts.md](../../../docs/refs/wasm/hosts.md)<br>[diagnose example](../../../examples/diagnose/README.md)<br>[diagnose.json](receipts/diagnose.json) |
| 05.5b · Wasmtime | WASI Preview 1 core command | R · `2 3 3 3 2 2 1 3` | 19/24 | 05- | The standalone control selected the Wasmtime command guide. Its recorded command exits zero with no preopens.<br>[wasmtime-preview1.md](../../../docs/refs/wasm/wasmtime-preview1.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[wasmtime-preview1.json](receipts/wasmtime-preview1.json) |
| 05.6 · Wasmtime, Node.js via jco | native component and ESM with core modules | R · `3 3 3 3 3 3 3 3` | 24/24 | 04- | The component prompt asks to verify the resulting export and the answer identifies both native and JavaScript invocation. The receipt checks the same result through both entry points.<br>[component-compose.md](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[component-compose.json](receipts/component-compose.json) |
| 05.7 · hosted Workers | Worker upload bundle and runtime settings | R · `3 3 3 2 3 3 3 3` | 23/24 | — | Both hosted Rust versions exposed the expected guest identity through a private service binding. Wrangler confirmed their D1 binding and runtime settings. Restored A read the B-written row. The common TS handler also served the JS, Rust, Go and TinyGo packages with the expected version and scan output.<br>[release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release example](../../../examples/worker-release/README.md) · [hosted_rollback.py](../../../tools/hosted_rollback.py) · [private_staging_probe.cjs](../../../tools/private_staging_probe.cjs)<br>[hosted-staging-rollback.json](../../../reports/worker-p0/hosted-staging-rollback.json) · [staging-provision.json](../../../reports/worker-p0/staging-provision.json) · [hosted-hot-path.json](../../../reports/worker-p0/hosted-hot-path.json) |

### Flow 06

**Test correctness, compatibility, and upgrades.** Version 20 used a fixed compatibility date. The two-Wrangler compiler matrix supplies upgrade evidence. An isolated hosted date or flag change is still open. [Flow test and scoring instructions](../../flows/06-test-and-upgrade.md)

| Case and host | Artifact | Grade and vector | Points | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 06.1 · local workerd | Rust module with JS glue and generated Rust Worker | R · `3 3 3 3 3 3 3 3` | 24/24 | 06+ | Two Wrangler releases and a registry toggle exercise both Rust fixtures. The deliberate mismatch returns 422.<br>[compatibility-upgrades.md](../../../docs/refs/cloudflare/compatibility-upgrades.md)<br>[worker-compat example](../../../examples/worker-compat/README.md)<br>[worker-compat.json](receipts/worker-compat.json) |
| 06.2 · Chromium, Bun, Wasmtime, Node.js via jco | core modules, Preview 1 command, component and transpiled ESM | R · `3 3 3 2 3 3 3 3` | 23/24 | — | The secondary smoke checks cover their recorded runtime versions. An upgrade verdict needs a baseline and candidate on the same fixtures.<br>[browser-bun.md](../../../docs/refs/wasm/browser-bun.md) · [wasmtime-preview1.md](../../../docs/refs/wasm/wasmtime-preview1.md) · [component-compose.md](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[browser.json](receipts/browser.json) · [wasmtime-preview1.json](receipts/wasmtime-preview1.json) · [component-compose.json](receipts/component-compose.json) |
| 06.3 · local workerd | Go/TinyGo core and matching glue | R · `3 3 3 2 3 3 3 3` | 23/24 | — | Go and TinyGo each passed two compiler/glue pairs across two Wrangler/workerd releases. The two negative controls stopped on a named missing import. The matrix compares inventories and emitted bytes. Same-family cross-version glue swaps remain untested.<br>[go-worker.md](../../../docs/refs/cloudflare/go-worker.md) · [tinygo-worker.md](../../../docs/refs/cloudflare/tinygo-worker.md) · [compatibility-upgrades.md](../../../docs/refs/cloudflare/compatibility-upgrades.md)<br>[go example](../../../examples/go/README.md) · [worker-compat example](../../../examples/worker-compat/README.md) · [go_upgrades.py](../../../tools/go_upgrades.py)<br>[go.json](receipts/go.json) · [tinygo.json](receipts/tinygo.json) · [go-upgrades.json](../../../reports/worker-p0/go-upgrades.json) |
| 06.4 · hosted Workers | staged Worker version and runtime settings | R · `3 3 2 2 3 3 3 3` | 22/24 | — | Two distinct Rust guest versions ran at the same compatibility date, flags and D1 binding. The staged A/B/A verdict covers code-version promotion and restoration. A date or flag change still needs a controlled experiment. The four-language trial also kept the compatibility date fixed.<br>[release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release example](../../../examples/worker-release/README.md) · [hosted_rollback.py](../../../tools/hosted_rollback.py) · [private_staging_probe.cjs](../../../tools/private_staging_probe.cjs)<br>[hosted-staging-rollback.json](../../../reports/worker-p0/hosted-staging-rollback.json) · [staging-provision.json](../../../reports/worker-p0/staging-provision.json) · [hosted-hot-path.json](../../../reports/worker-p0/hosted-hot-path.json) |

### Flow 07

**Measure and optimize size and performance.** The local replay verified 272 saved requests against their outputs and CPU events and reproduced the no-port decision. Timing attribution for the first JS scans and measurements on secondary hosts remain open. [Flow test and scoring instructions](../../flows/07-measure-and-optimize.md)

| Case and host | Artifact | Grade and vector | Points | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 07.1 · local workerd | JS baseline, raw core, Binaryen core, and upload bundles | R · `2 3 3 3 3 3 1 3` | 21/24 | 07+, 03- | The measurement prompt and optimizer control found the raw/optimized/JS comparison. The complete bundle grew even though the core shrank.<br>[measure.md](../../../docs/refs/guides/measure.md)<br>[benchmark example](../../../examples/benchmark/README.md)<br>[benchmark.json](receipts/benchmark.json) |
| 07.2 · local workerd | JS CPU profile and Rust core with TS | R · `2 3 3 3 3 3 2 3` | 22/24 | 01+ | The port decision explicitly called for a Worker latency budget. The selected profile-and-port workflow measures the complete request and records the decision.<br>[hot-path-port.md](../../../docs/refs/cloudflare/hot-path-port.md)<br>[worker-hot-path example](../../../examples/worker-hot-path/README.md)<br>[hot-path.json](receipts/hot-path.json) |
| 07.3 · hosted Workers | Four Worker upload bundles, per-request CPU events, client latency samples and a separate JS pprof | R · `3 3 3 2 3 3 3 3` | 23/24 | — | The offline replay matched 272 timed responses to their expected bytes, counts and versioned CPU events. It reproduced the percentiles and budget decision. An earlier run stopped on missing trace events and restored staging. The completed run checked full trace coverage and recovery. The separate 10-second JS profile contained one idle sample.<br>[hot-path-port.md](../../../docs/refs/cloudflare/hot-path-port.md) · [release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-hot-path example](../../../examples/worker-hot-path/README.md) · [protocol.json](../../../examples/worker-hot-path/hosted/protocol.json) · [hosted_hot_path.py](../../../tools/hosted_hot_path.py)<br>[hosted-staging-rollback.json](../../../reports/worker-p0/hosted-staging-rollback.json) · [hot-path-readiness-attempt-2.json](../../../reports/worker-p0/hot-path-readiness-attempt-2.json) · [hot-path-tail-attempt.json](../../../reports/worker-p0/hot-path-tail-attempt.json) |
| 07.4 · browser, JS runtimes, Wasmtime | core and component benchmarks | P · `1 1 2 1 1 1 1 2` | 10/24 | — | Browser, JS runtime and Wasmtime examples prove loading or execution. Equivalent size, startup and throughput measurements remain open.<br>[host-boundaries.md](../../../docs/refs/wasm/design/host-boundaries.md) · [measure.md](../../../docs/refs/guides/measure.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md) |

### Flow 08

**Diagnose failures and observe production behavior.** The release receipt correlates the failing request with the guest version and digest. The separate JS CPU profile sampled a single idle frame. A symbolicated guest frame and an alert exercise would extend this case. [Flow test and scoring instructions](../../flows/08-diagnose-and-observe.md)

| Case and host | Artifact | Grade and vector | Points | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 08.1 · Node.js | valid and truncated core modules and WASI Preview 1 command | R · `3 3 3 3 3 3 3 3` | 24/24 | 08-, 07- | Startup-failure controls found the binary diagnosis guide. Its Node fixture distinguishes CompileError from LinkError and verifies the correction.<br>[diagnose.md](../../../docs/refs/guides/diagnose.md)<br>[diagnose example](../../../examples/diagnose/README.md)<br>[diagnose.json](receipts/diagnose.json) |
| 08.2 · local workerd | generated Rust Worker, release package and structured logs | R · `3 3 3 2 3 3 3 3` | 23/24 | — | Local receipts reproduce generated-entry recovery and correlate the controlled guest failure to the release. The two-build rehearsal also identifies distinct guest digests.<br>[release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md) · [rust-worker.md](../../../docs/refs/cloudflare/rust-worker.md)<br>[worker-release example](../../../examples/worker-release/README.md) · [rust-worker example](../../../examples/rust-worker/README.md) · [staging_rollback.py](../../../tools/staging_rollback.py)<br>[release.json](receipts/release.json) · [staging-rollback-local.json](../../../reports/worker-p0/staging-rollback-local.json) · [release.json](../../../reports/worker-p0/regressions/release.json) |
| 08.3 · WAC, Wasmtime, Node.js via jco | provider and consumer components and generated ESM | R · `3 3 3 2 3 3 3 3` | 23/24 | — | WAC rejects an incompatible provider, and the replacement works on both hosts. The successful composition prompt did not ask to diagnose the mismatch.<br>[component-compose.md](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[component-compose.json](receipts/component-compose.json) |
| 08.4 · hosted Workers | Wasm bundle and operational telemetry | R · `3 3 3 3 3 3 3 3` | 24/24 | 08+ | B’s version-filtered tail bound the failing request to its Wasm digest and guest_execution stage. A returned HTTP 200 after rollback under a new deployment ID. Broader tracing, alerts and symbolication remain open. The benchmark matched 272 request CPU events and recovered from dropped events in an excluded run. Its separate JS profile sampled only an idle frame.<br>[release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release example](../../../examples/worker-release/README.md) · [hosted_rollback.py](../../../tools/hosted_rollback.py) · [private_staging_probe.cjs](../../../tools/private_staging_probe.cjs)<br>[hosted-staging-rollback.json](../../../reports/worker-p0/hosted-staging-rollback.json) · [hosted-hot-path.pprof.gz](../../../reports/worker-p0/hosted-hot-path.pprof.gz) · [hot-path-tail-attempt.json](../../../reports/worker-p0/hot-path-tail-attempt.json) |

### Flow 09

**Secure the host–guest boundary and supply chain.** The earlier combined 09.4 is now hosted 09.4 and upstream 09.5, matching the installed flow page. The staging case earns 3 for the verifier, the signed contract, direct entry cue and named runnable asset, positive and negative examples, checkpointed runbook, verified stop and restoration, and source and version receipts. Discovery earns 2 for the signed-specific cue. The upstream case earns 1 each for adjacent hash tooling, input inventory, a guide boundary, technical routing language, handoff notes and scoped adjacent evidence. Upstream examples and recovery earn 0. [Flow test and scoring instructions](../../flows/09-boundary-and-provenance.md)

| Case and host | Artifact | Grade and vector | Points | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 09.1 · local workerd, Node.js | raw core module, allowlist, and packaged JS/Wasm | R · `3 3 3 3 3 3 3 3` | 24/24 | 09+ | A third-party guest request selected pre-start import checks, bounded input and packaged-file verification. The local fixture exercises allows, denials and digest mismatches. The signed manifest checks are assessed in the hosted package case 09.4.<br>[guest-capabilities.md](../../../docs/refs/cloudflare/guest-capabilities.md)<br>[worker-security example](../../../examples/worker-security/README.md)<br>[security.json](receipts/security.json) |
| 09.2 · Wasmtime | WASI Preview 1 command and store resource policies | G · `2 1 2 2 1 2 2 2` | 14/24 | — | The Preview 1 command runs with zero preopens. Store limits, fuel and denied file access still require boundary tests.<br>[host-boundaries.md](../../../docs/refs/wasm/design/host-boundaries.md) · [wasmtime-preview1.md](../../../docs/refs/wasm/wasmtime-preview1.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[wasmtime-preview1.json](receipts/wasmtime-preview1.json) |
| 09.3 · Chromium | served core module with shared memory | P · `2 2 2 2 2 2 1 2` | 15/24 | — | Browser isolation and shared-memory fallback ran locally. A threaded guest resource policy remains partial.<br>[browser-bun.md](../../../docs/refs/wasm/browser-bun.md) · [host-boundaries.md](../../../docs/refs/wasm/design/host-boundaries.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[browser.json](receipts/browser.json) |
| 09.4 · hosted Workers | Signed final JS entry, wasm-bindgen glue and Rust core module in an inactive Worker version | R · `3 3 3 2 3 3 3 3` | 23/24 | — | Version 20 returned the three signed module hashes, runtime settings and full manifest-digest tag. The five negative controls stopped before upload. The fixture pins a locally enrolled issuer and producer. The earlier Worker held 100% of traffic at both observations.<br>[guest-capabilities.md](../../../docs/refs/cloudflare/guest-capabilities.md)<br>[worker-security example](../../../examples/worker-security/README.md) · [check_signed.py](../../../examples/worker-security/check_signed.py) · [manifest.json](../../../examples/worker-security/signed/manifest.json)<br>[signed-package-controls.json](../../../reports/worker-p0/signed-package-controls.json) · [signed-staging-version.json](../../../reports/worker-p0/signed-staging-version.json) |
| 09.5 · cross-host build chain | Upstream dependency and organizational producer attestation | P · `1 1 1 1 0 1 0 1` | 6/24 | — | The ABI manifest can inventory lockfiles and toolchain selectors. The release guide identifies independent CI identity and key custody as outstanding. There is no upstream attestation fixture, verification of dependency builders, or recovery check for missing materials.<br>[guest-capabilities.md](../../../docs/refs/cloudflare/guest-capabilities.md)<br>[worker-security example](../../../examples/worker-security/README.md) · [wasm_provenance.py](../../../tools/wasm_provenance.py)<br>[security.json](../../../reports/worker-p1/security.json) · [signed-package-controls.json](../../../reports/worker-p0/signed-package-controls.json) · [signed-staging-version.json](../../../reports/worker-p0/signed-staging-version.json) |

### Flow 10

**Deploy, operate, and roll back.** The signed upload preserved the active deployment. The A/B/A and D1 receipts establish active release recovery. Simultaneous version traffic and a complete release on a secondary host are still open. [Flow test and scoring instructions](../../flows/10-release-and-recover.md)

| Case and host | Artifact | Grade and vector | Points | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 10.1 · local workerd | packaged Rust Worker and reused local D1 directory | R · `3 3 3 3 3 3 3 3` | 24/24 | 10+, 06- | Distinct local Rust builds reproduced A → B → A and restored A could read B’s row after the additive migration. The legacy configuration-switch rehearsal also passed its regression check.<br>[release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release example](../../../examples/worker-release/README.md) · [staging_rollback.py](../../../tools/staging_rollback.py)<br>[release.json](receipts/release.json) · [staging-rollback-local.json](../../../reports/worker-p0/staging-rollback-local.json) · [release.json](../../../reports/worker-p0/regressions/release.json) |
| 10.2 · hosted Workers | upload bundle, deployment version, traffic and D1 | R · `3 3 3 2 3 3 3 3` | 23/24 | — | Three 100% deployments returned 200, controlled 500, and 200. After rollback an independent deployment query found the original A version, and direct SQL confirmed both migrations and the B writer marker. The benchmark journal independently records restoration of the original traffic assignment and the existing D1 row after profiling. The separate signature-gated upload added an inactive version and preserved the observed traffic assignment. The rollback assertion uses the active A/B/A rehearsal.<br>[release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release example](../../../examples/worker-release/README.md) · [hosted_rollback.py](../../../tools/hosted_rollback.py) · [private_staging_probe.cjs](../../../tools/private_staging_probe.cjs)<br>[hosted-staging-rollback.json](../../../reports/worker-p0/hosted-staging-rollback.json) · [hosted-hot-path.json](../../../reports/worker-p0/hosted-hot-path.json) · [signed-staging-version.json](../../../reports/worker-p0/signed-staging-version.json) |
| 10.3 · browser, other serverless hosts, standalone Wasm hosts | released Wasm and host-specific packaging | Gap · `0 0 0 0 0 0 0 0` | 0/24 | — | The secondary-host fixtures stop at execution. Releasing a version and restoring an earlier one on those hosts has no guide or rehearsal.<br>[hosts.md](../../../docs/refs/wasm/hosts.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md) |

## Reproduce the local checks

From the installed skill root, run the signed-package unit checks and the offline benchmark verifier. The signed-package runbook also gives commands for replaying the recorded UUID and exercising all five stops with a transport that counts connection attempts. [Replay and control commands](../../../examples/worker-security/README.md)

```sh
python3 -m unittest discover -s tests -p test_signed_worker.py
python3 tools/hosted_hot_path.py verify reports/worker-p0/hosted-hot-path.json
```
