# Installed workflow review after the compiler matrix and hosted rollback

The installed skill earns **824/984 (83.7%)**, up 38 points from 786/984. Recorded execution covers **31 of 41 cases**, including four of the six hosted Workers cases. The remaining ten cases split into five with actionable guidance, four with partial coverage and one uncovered release workflow. [Prior installed review](installed-rescore.md) · [Scoring criteria](../../CRITERIA.md)

Both previous P0 acceptance checks passed. Go 1.26.10 and 1.27.4 targeted js/wasm. TinyGo 0.44.0 and 0.45.0 targeted wasm reactors with their corresponding Go frontends. Each matched guest/glue pair ran under Wrangler 4.169.0 and 4.170.0 on local workerd 1.20261127.1 and 1.20261129.1, respectively. All 24 requests returned 42. The cross-family controls returned HTTP 422 at instantiation, with a Go LinkError and a TinyGo TypeError. Both compilers changed the guest bytes while preserving the import/export inventories. The stock Go glue bytes matched across the two releases, and the TinyGo glue changed. [Compiler matrix](../../../reports/worker-p0/go-upgrades.json)

On private Cloudflare staging, two Rust wasm32-unknown-unknown guest builds used rustc 1.100.1, worker-build 0.9.0, wasm-bindgen 0.2.130 and Wrangler 4.170.0. At compatibility date 2026-12-01 with empty flags, three deployments served A, B and restored A at 100% each. Their workloads returned 200, the controlled 500 and 200. B’s live tail matched the request ID and guest digest. An independent query found the original A active, both migrations present, and the row carrying B’s writer marker. The hosted engine revision was not reported. [Hosted rehearsal](../../../reports/worker-p0/hosted-staging-rollback.json) · [Independent readback](../../../reports/worker-p0/staging-provision.json)

All points below come from the installed files and recorded observations. This review made no deployments. The same historical 10 positive and 10 nearby chats selected their expected routes. The installed entry hash and selected guide paths still match. The compatibility and release guides gained material after those chats. Discovery credit stays at 3 for the same 15 scoped cases. [Selection evidence](d1-routing-selection.json) · [Installed input hashes](post-p0-installed-inputs.json)

## Workflow scores

R means recorded execution, G actionable guidance, P partial coverage, and Gap an uncovered outcome. Each case has eight criteria worth three points apiece.

| Workflow | Prior installed | Current | Change | R / G / P / Gap |
| --- | --- | --- | --- | --- |
| [01 · Decide whether to use Wasm and choose a toolchain](#flow-01) | 53/72 | 53/72 | +0 | 1 / 2 / 0 / 0 |
| [02 · Compile, link, package, and reproduce a build](#flow-02) | 87/96 | 88/96 | +1 | 4 / 0 / 0 / 0 |
| [03 · Inspect and transform artifacts](#flow-03) | 78/96 | 78/96 | +0 | 3 / 0 / 1 / 0 |
| [04 · Design interfaces and compose modules or components](#flow-04) | 63/72 | 63/72 | +0 | 2 / 1 / 0 / 0 |
| [05 · Integrate with a host and manage execution](#flow-05) | 168/192 | 175/192 | +7 | 8 / 0 / 0 / 0 |
| [06 · Test correctness, compatibility, and upgrades](#flow-06) | 79/96 | 92/96 | +13 | 4 / 0 / 0 / 0 |
| [07 · Measure and optimize size and performance](#flow-07) | 67/96 | 67/96 | +0 | 2 / 1 / 1 / 0 |
| [08 · Diagnose failures and observe production behavior](#flow-08) | 85/96 | 94/96 | +9 | 4 / 0 / 0 / 0 |
| [09 · Secure the host–guest boundary and supply chain](#flow-09) | 67/96 | 67/96 | +0 | 1 / 1 / 2 / 0 |
| [10 · Deploy, operate, and roll back](#flow-10) | 39/72 | 47/72 | +8 | 2 / 0 / 0 / 1 |
| **All workflows** | 786/984 | 824/984 | +38 | 31 / 5 / 4 / 1 |

## Criterion totals

Each criterion has 123 possible points across 41 cases.

| Criterion | Prior | Current | Change |
| --- | --- | --- | --- |
| Tooling | 95 | 102 | +7 |
| Contracts | 99 | 105 | +6 |
| Reachability | 109 | 111 | +2 |
| Discoverability | 93 | 93 | +0 |
| Examples | 95 | 103 | +8 |
| Runbooks | 101 | 106 | +5 |
| Recovery | 88 | 93 | +5 |
| Evidence | 106 | 111 | +5 |

## Host coverage matrix

Multi-host cases appear once under every applicable host. WAC identifies a build tool. Case 06.3 moves from the generic Cloudflare Workers group to local workerd, where the compiler matrix ran. The two groups therefore have different denominators from the prior review.

| Host or build context | Cases | Prior installed | Current | R / G / P / Gap | Discovery 3 |
| --- | --- | --- | --- | --- | --- |
| Bun | 3 | 63/72 | 63/72 | 3 / 0 / 0 / 0 | 0 |
| Chromium | 3 | 59/72 | 59/72 | 2 / 0 / 1 / 0 | 0 |
| Cloudflare Workers | 1 | 34/48 | 17/24 | 0 / 1 / 0 / 0 | 0 |
| Deno | 1 | 19/24 | 19/24 | 1 / 0 / 0 / 0 | 0 |
| JS runtimes | 3 | 38/72 | 38/72 | 0 / 2 / 1 / 0 | 0 |
| Node.js | 5 | 114/120 | 114/120 | 5 / 0 / 0 / 0 | 3 |
| Node.js via jco | 6 | 140/144 | 140/144 | 6 / 0 / 0 / 0 | 2 |
| WAC | 1 | 23/24 | 23/24 | 1 / 0 / 0 / 0 | 0 |
| Wasmtime | 9 | 183/216 | 183/216 | 7 / 1 / 1 / 0 | 3 |
| browser | 4 | 38/96 | 38/96 | 0 / 2 / 1 / 1 | 0 |
| cross-host build chain | 1 | 14/24 | 14/24 | 0 / 0 / 1 / 0 | 0 |
| hosted Workers | 6 | 90/144 | 120/144 | 4 / 1 / 1 / 0 | 1 |
| local workerd | 14 | 296/312 | 321/336 | 14 / 0 / 0 / 0 | 9 |
| multiple hosts | 1 | 10/24 | 10/24 | 0 / 0 / 1 / 0 | 0 |
| other serverless hosts | 1 | 0/24 | 0/24 | 0 / 0 / 0 / 1 | 0 |
| standalone Wasm hosts | 2 | 13/48 | 13/48 | 0 / 1 / 0 / 1 | 0 |

## Artifact coverage matrix

Each case belongs to one artifact family. These rows sum to all 41 cases.

| Artifact family | Cases | Prior installed | Current | R / G / P / Gap | Discovery 3 |
| --- | --- | --- | --- | --- | --- |
| Component and bindings | 5 | 117/120 | 117/120 | 5 / 0 / 0 / 0 | 2 |
| Core and JS glue | 7 | 134/168 | 141/168 | 5 / 2 / 0 / 0 | 1 |
| Core binary transformation | 2 | 31/48 | 31/48 | 1 / 0 / 1 / 0 | 0 |
| Guest and package policy | 4 | 67/96 | 67/96 | 1 / 1 / 2 / 0 | 1 |
| Inspection inputs | 2 | 48/48 | 48/48 | 2 / 0 / 0 / 0 | 2 |
| JS bundle and Wasm sidecar | 1 | 19/24 | 19/24 | 1 / 0 / 0 / 0 | 0 |
| Multi-host smoke suite | 1 | 23/24 | 23/24 | 1 / 0 / 0 / 0 | 0 |
| Other release package | 1 | 0/24 | 0/24 | 0 / 0 / 0 / 1 | 0 |
| Performance measurements | 5 | 90/120 | 90/120 | 3 / 1 / 1 / 0 | 3 |
| Target or host decision | 1 | 13/24 | 13/24 | 0 / 1 / 0 / 0 | 0 |
| WASI command | 2 | 42/48 | 42/48 | 2 / 0 / 0 / 0 | 1 |
| Worker and D1 | 2 | 48/48 | 48/48 | 2 / 0 / 0 / 0 | 2 |
| Worker deployment and telemetry | 4 | 68/96 | 92/96 | 4 / 0 / 0 / 0 | 1 |
| Worker package | 4 | 86/96 | 93/96 | 4 / 0 / 0 / 0 | 2 |

## Remaining gaps in priority order

The two previous P0 items are closed for their tested configurations. The order below reflects the next decision a Workers user faces, the consequences of a wrong answer and the effort required to get decisive evidence. Each item names a testable completion condition.

**1. P0 · Measure the same hot path on hosted Workers** (01.1, 01.2, 07.2, 07.3). The primary adoption decision still relies on local measurements. The compiler matrix answers whether each guest loads, and the rollback validates state recovery. On authorized staging, freeze inputs, traffic mix and a latency and CPU budget. Compare JS, Rust, Go and TinyGo at identical outputs. Record shipped bytes, first-request and warm latency distributions, throughput and a hosted CPU profile. State which implementation meets the budget.

**2. P1 · Verify signed artifact provenance on the deployment path** (09.1, 09.4). The new receipt records digests and version identity. The delivery chain still lacks an independently trusted producer identity. Pin a trusted issuer and signer, verify a signed manifest for the actual JS and Wasm before upload, and demonstrate rejection of an altered artifact and an unexpected signer. Bind the verified digest to the resulting Worker version.

**3. P1 · Exercise a hosted runtime change and partial rollout** (05.7, 06.4, 08.4, 10.2). The observed rehearsal fixed the compatibility settings, sent 100% to each version and used a backwards-compatible D1 change. A partial rollout must tolerate simultaneous readers and writers. First change only one compatibility date or flag on the same package and compare the same oracle. In a separate controlled canary, observe both versions serving requests, verify old and new readers and writers against the expanded schema, then restore traffic and check retained state. Exercise the stop for an incompatible schema on a disposable database.

**4. P1 · Prove a release and recovery on one secondary host** (10.3). This is the only lane graded Gap. Browser loading and component invocation receipts end before release and restoration. Serve two immutable JS/Wasm pairs on a local browser origin. Observe A, activate B, reject an intentionally mixed cached loader and guest, then restore A and verify the version pair and response. Keep other hosts open.

**5. P1 · Test enforced guest capabilities and resource limits** (09.2). The Wasmtime smoke test opens no directories. It supplies no denied filesystem operation or exhausted execution budget. Pin a Wasmtime host and guest. Record an allowed read with a preopen, a denied read without it, and the resulting stop on a configured fuel or memory limit. Verify the host accepts a subsequent healthy request.

**6. P2 · Exercise boundary ownership and component version evolution** (04.2, 04.3, 05.6). The Workers ABI example is exercised, while the secondary-host ownership and WIT cases are mostly scalar. Use a string or list plus an owned or borrowed resource. Verify cleanup on success and error in the JS and component hosts. Reject an incompatible provider version, then run a compatible replacement.

**7. P2 · Extend upgrade and target selection beyond the tested pins** (01.3, 05.4, 05.5b, 06.2, 06.3). The secondary suites test individual runtime versions. The Go/TinyGo matrix crosses each compiler and its matched glue with two Wrangler versions, and its negative controls cross language families. Choose one secondary runtime and test the same fixture before and after a version change. Record the target selection rule, tool versions and earliest divergent phase. For a Preview 2 claim, pin the world and demonstrate its declared imports in the target host. For Go/TinyGo, test same-family glue revisions in a fixed runtime and record the result.

**8. P2 · Verify binary rewrites and guest source-level diagnosis** (03.2, 03.4, 08.1, 08.2, 08.4). Existing evidence covers optimizer output and a request-correlated Rust error. A controlled instruction rewrite and a symbolicated guest failure still lack receipts. Make a small WAT edit on an owned fixture, compare imports and exports, validate both modules and run an equivalence oracle. Preserve the corresponding debug metadata and map a controlled guest failure to source.

**9. P2 · Measure secondary hosts and browser concurrency** (05.3, 07.4, 09.3). Browser isolation and fallback are covered. Thread execution and non-Workers request costs have separate acceptance conditions. Run real browser workers with shared memory, deterministic results, bounded concurrency and a fallback. On a named secondary runtime compare equivalent JS and Wasm workloads, preserving size, startup and steady-state measurements.

**10. P2 · Broaden build, binding and prompt coverage** (01.2, 02.1, 02.2, 05.1, 05.5b, 06.3, 10.2). One build platform and a private D1-backed Rust Worker bound the portability claim. The earlier prompt set did not specifically target Go/TinyGo upgrades or a hosted staging rollback. Compare identical pinned builds in two clean build environments, or add a distinct binding with a failing write and a successful reopen. Add fresh positive/nearby pairs for Go/TinyGo upgrade selection and hosted rollback versus local restart before increasing discovery scores.


## Case scores and evidence

Vectors follow the rubric order of tooling, contracts, reachability, discoverability, examples, runbooks, recovery and provenance. The route column identifies an earlier positive (+) or nearby (−) prompt in a verified pair. Each change below compares the same case with its prior installed assessment.

### Flow 01

Decide whether to use Wasm and choose a toolchain.

| Case and host | Artifact | Grade / vector | Change | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 01.1 · local workerd | TypeScript baseline and Rust wasm32 core plus TypeScript | R · `3 3 3 3 3 3 2 3` | +0 | 01+ | The UTF-8 port decision uses a sampled CPU profile, two payload sizes and explicit end-to-end latency budgets.<br>[hot-path-port](../../../docs/refs/cloudflare/hot-path-port.md)<br>[worker-hot-path](../../../examples/worker-hot-path/README.md)<br>[hot-path](receipts/hot-path.json) |
| 01.2 · Cloudflare Workers | Go/TinyGo core and JS glue, generated Rust Worker | G · `2 2 3 2 2 2 2 2` | +0 | — | The matrix establishes two viable compiler/glue pairs per language on workerd, and the rehearsal establishes a viable hosted Rust Worker. A shared application workload and decision budget across languages remain open.<br>[go-worker](../../../docs/refs/cloudflare/go-worker.md) · [tinygo-worker](../../../docs/refs/cloudflare/tinygo-worker.md) · [rust-module-worker](../../../docs/refs/cloudflare/rust-module-worker.md) · [rust-worker](../../../docs/refs/cloudflare/rust-worker.md) · [compatibility-upgrades](../../../docs/refs/cloudflare/compatibility-upgrades.md) · [release-and-observe](../../../docs/refs/cloudflare/release-and-observe.md)<br>[go](../../../examples/go/README.md) · [tinygo](../../../examples/tinygo/README.md) · [rust-module](../../../examples/rust-module/README.md) · [rust-worker](../../../examples/rust-worker/README.md) · [worker-compat](../../../examples/worker-compat/README.md) · [worker-release](../../../examples/worker-release/README.md)<br>[go](receipts/go.json) · [tinygo](receipts/tinygo.json) · [rust-module](receipts/rust-module.json) · [rust-worker](receipts/rust-worker.json) · [go-upgrades](../../../reports/worker-p0/go-upgrades.json) · [hosted-staging-rollback](../../../reports/worker-p0/hosted-staging-rollback.json) |
| 01.3 · browser, JS runtimes, standalone Wasm hosts | core, WASI, or component target selection | G · `2 1 2 2 1 2 1 2` | +0 | — | Host and compiler selection tables give decision checks. The Node/Deno fixture covers one import-free core.<br>[hosts](../../../docs/refs/wasm/hosts.md) · [toolchains](../../../docs/refs/wasm/toolchains.md)<br>[js-host-probes](../../../docs/refs/wasm/refined/js-host-probes.md)<br>[js-host-probes](receipts/js-host-probes.json) |

### Flow 02

Compile, link, package, and reproduce a build.

| Case and host | Artifact | Grade / vector | Change | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 02.1 · local workerd | Go and TinyGo core modules and TypeScript glue | R · `3 3 3 2 3 3 2 3` | +1 | — | Both compiler versions for each language produced loaders and Wasm packages. The wrapper checks the distributed glue hash and packaged guest bytes across two Wrangler versions. Same-input clean rebuilds on independent build machines remain open.<br>[go-worker](../../../docs/refs/cloudflare/go-worker.md) · [tinygo-worker](../../../docs/refs/cloudflare/tinygo-worker.md) · [compatibility-upgrades](../../../docs/refs/cloudflare/compatibility-upgrades.md)<br>[go](../../../examples/go/README.md) · [tinygo](../../../examples/tinygo/README.md) · [worker-compat](../../../examples/worker-compat/README.md) · [go_upgrades](../../../tools/go_upgrades.py)<br>[go](receipts/go.json) · [tinygo](receipts/tinygo.json) · [go-upgrades](../../../reports/worker-p0/go-upgrades.json) |
| 02.2 · local workerd | Rust library and TypeScript, generated Rust Worker | R · `3 3 3 3 3 3 3 3` | +0 | 02+, 02- | Both sides of the pair distinguish Rust library glue from a generated Rust fetch entry. The clean-build matrix compares both packages.<br>[compatibility-upgrades](../../../docs/refs/cloudflare/compatibility-upgrades.md) · [rust-module-worker](../../../docs/refs/cloudflare/rust-module-worker.md) · [rust-worker](../../../docs/refs/cloudflare/rust-worker.md)<br>[worker-compat](../../../examples/worker-compat/README.md)<br>[worker-compat](receipts/worker-compat.json) |
| 02.3 · Bun | emitted JavaScript and hashed Wasm asset | R · `2 3 3 2 3 2 1 3` | +0 | — | Bun ran the source import and emitted bundle, and the sidecar bytes matched the input.<br>[browser-bun](../../../docs/refs/wasm/browser-bun.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[bun](receipts/bun.json) |
| 02.4 · Wasmtime, Node.js via jco | WAT/WIT sources, component binary, ESM and core modules | R · `3 3 3 2 3 3 3 3` | +0 | — | The component fixture builds native and jco artifacts. The composition prompt covered wiring and invoking the export, rather than reproducing the full packaging process.<br>[component-compose](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[component-compose](receipts/component-compose.json) |

**02.1.** Tooling 2→3. The runner checks the package and exercises a deliberately mismatched loader. Recovery stays at 2 for rebuilding a corrected package after a failed build.

### Flow 03

Inspect and transform artifacts.

| Case and host | Artifact | Grade / vector | Change | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 03.1 · Node.js | valid core, malformed core, WASI Preview 1 command | R · `3 3 3 3 3 3 3 3` | +0 | 03+ | The core-inspection request found the diagnostic guide whose Node fixture distinguishes malformed bytes from a missing callable and records the validation offset.<br>[diagnose](../../../docs/refs/guides/diagnose.md)<br>[diagnose](../../../examples/diagnose/README.md)<br>[diagnose](receipts/diagnose.json) |
| 03.2 · local workerd | raw and Binaryen-transformed core module | R · `2 3 3 2 3 3 2 3` | +0 | — | The optimizer fixture compares contract inventories and checks responses. Cost measurement alone leaves the transform verification route untested.<br>[hot-path-port](../../../docs/refs/cloudflare/hot-path-port.md) · [measure](../../../docs/refs/guides/measure.md)<br>[worker-hot-path](../../../examples/worker-hot-path/README.md)<br>[hot-path](receipts/hot-path.json) |
| 03.3 · Wasmtime, Node.js via jco | component binary and emitted core modules | R · `3 3 3 2 3 3 3 3` | +0 | — | The fixture checks the composed world and jco sidecar kinds. No prompt asks to inspect both representations.<br>[component-compose](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[component-compose](receipts/component-compose.json) |
| 03.4 · multiple hosts | arbitrary hand-edited Wasm binary | P · `1 1 2 1 1 1 1 2` | +0 | — | Binary structure and validation are documented. A hand-edited rewrite with behavioral and metadata checks is missing.<br>[diagnose](../../../docs/refs/guides/diagnose.md)<br>[diagnose](../../../examples/diagnose/README.md)<br>[diagnose](receipts/diagnose.json) |

### Flow 04

Design interfaces and compose modules or components.

| Case and host | Artifact | Grade / vector | Change | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 04.1 · local workerd | Rust core and TypeScript ABI | R · `3 3 3 3 3 3 3 3` | +0 | 04+ | The local ABI fixture exercises UTF-8 transfers, a stale view after memory growth, cleanup on error and overlapping requests.<br>[worker-abi](../../../docs/refs/cloudflare/worker-abi.md)<br>[worker-abi](../../../examples/worker-abi/README.md)<br>[worker-abi](receipts/worker-abi.json) |
| 04.2 · Wasmtime, Node.js via jco | native component and ESM with core modules | R · `3 3 3 3 3 3 3 3` | +0 | 04- | The component side of the ABI/composition pair identifies WAC wiring and invocation in Wasmtime or Node. The fixture also rejects the wrong provider signature.<br>[component-compose](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[component-compose](receipts/component-compose.json) |
| 04.3 · browser, JS runtimes | core module and JS glue | G · `2 1 2 2 2 2 2 2` | +0 | — | Scalar imports and a view-growth probe cover part of this case. The generic ownership control gives no browser-specific ownership evidence.<br>[abi-memory](../../../docs/refs/wasm/design/abi-memory.md) · [hosts](../../../docs/refs/wasm/hosts.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md) · [js-host-probes](../../../docs/refs/wasm/refined/js-host-probes.md)<br>[browser](receipts/browser.json) · [bun](receipts/bun.json) · [js-host-probes](receipts/js-host-probes.json) |

### Flow 05

Integrate with a host and manage execution.

| Case and host | Artifact | Grade / vector | Change | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 05.1 · local workerd | Go/TinyGo and Rust core with JS/TS, generated Rust Worker | R · `3 3 3 2 3 3 2 3` | +1 | — | The Go and TinyGo module fixtures served 24 correct requests across eight workerd configurations. The two cross-family swaps failed at instantiation. Earlier local Rust receipts cover the other artifacts in this case.<br>[go-worker](../../../docs/refs/cloudflare/go-worker.md) · [tinygo-worker](../../../docs/refs/cloudflare/tinygo-worker.md) · [rust-module-worker](../../../docs/refs/cloudflare/rust-module-worker.md) · [rust-worker](../../../docs/refs/cloudflare/rust-worker.md) · [compatibility-upgrades](../../../docs/refs/cloudflare/compatibility-upgrades.md)<br>[go](../../../examples/go/README.md) · [tinygo](../../../examples/tinygo/README.md) · [rust-module](../../../examples/rust-module/README.md) · [rust-worker](../../../examples/rust-worker/README.md) · [worker-compat](../../../examples/worker-compat/README.md) · [go_upgrades](../../../tools/go_upgrades.py)<br>[go](receipts/go.json) · [tinygo](receipts/tinygo.json) · [rust-module](receipts/rust-module.json) · [rust-worker](receipts/rust-worker.json) · [go-upgrades](../../../reports/worker-p0/go-upgrades.json) |
| 05.2 · local workerd | generated Rust Worker and local D1 binding | R · `3 3 3 3 3 3 3 3` | +0 | 05+, 10- | The fixed-version local restart fixture preserved the row in D1 and rejected malformed writes. The hosted result separately covers switching Worker versions.<br>[rust-worker-d1](../../../docs/refs/cloudflare/rust-worker-d1.md)<br>[rust-worker-d1](../../../examples/rust-worker-d1/README.md)<br>[rust-worker-d1](receipts/rust-worker-d1.json) · [rust-worker-d1](../../../reports/worker-p0/regressions/rust-worker-d1.json) |
| 05.3 · Chromium, Bun | import-bearing core module and JS, with browser shared variant or bundled Bun asset | R · `2 3 3 2 3 3 2 3` | +0 | — | Chromium ran isolated and fallback streaming paths. Bun ran the source and packaged sidecar. Neither route was prompted.<br>[browser-bun](../../../docs/refs/wasm/browser-bun.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[browser](receipts/browser.json) · [bun](receipts/bun.json) |
| 05.4 · Node.js, Deno | import-free core module and JS/TS loader | R · `2 3 3 2 2 2 2 3` | +0 | — | Node loaded the core through two import paths. Deno type-checked and ran it. The core has no host imports.<br>[hosts](../../../docs/refs/wasm/hosts.md)<br>[js-host-probes](../../../docs/refs/wasm/refined/js-host-probes.md)<br>[js-host-probes](receipts/js-host-probes.json) |
| 05.5a · Node.js | WASI Preview 1 core command | R · `3 3 3 2 3 3 3 3` | +0 | — | Node linked the Preview 1 import and started the command. The standalone control explicitly named Wasmtime.<br>[diagnose](../../../docs/refs/guides/diagnose.md) · [hosts](../../../docs/refs/wasm/hosts.md)<br>[diagnose](../../../examples/diagnose/README.md)<br>[diagnose](receipts/diagnose.json) |
| 05.5b · Wasmtime | WASI Preview 1 core command | R · `2 3 3 3 2 2 1 3` | +0 | 05- | The standalone control selected the Wasmtime command guide. Its recorded command exits zero with no preopens.<br>[wasmtime-preview1](../../../docs/refs/wasm/wasmtime-preview1.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[wasmtime-preview1](receipts/wasmtime-preview1.json) |
| 05.6 · Wasmtime, Node.js via jco | native component and ESM with core modules | R · `3 3 3 3 3 3 3 3` | +0 | 04- | The component prompt asks to verify the resulting export and the answer identifies both native and JavaScript invocation. The receipt checks the same result through both entry points.<br>[component-compose](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[component-compose](receipts/component-compose.json) |
| 05.7 · hosted Workers | Worker upload bundle and runtime settings | R · `3 3 3 2 3 3 3 3` | +6 | — | Both hosted Rust versions exposed the expected guest identity through a private service binding. Wrangler confirmed their D1 binding and runtime settings. Restored A read the B-written row.<br>[release-and-observe](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release](../../../examples/worker-release/README.md) · [staging_rollback](../../../tools/staging_rollback.py) · [hosted_rollback](../../../tools/hosted_rollback.py) · [private_staging_probe](../../../tools/private_staging_probe.cjs)<br>[hosted-staging-rollback](../../../reports/worker-p0/hosted-staging-rollback.json) · [staging-provision](../../../reports/worker-p0/staging-provision.json) |

**05.1.** Tooling 2→3. Actual workerd calls exercise matched and mismatched loaders. The combined integration case has a diagnosed startup failure but no recorded repair sequence for those loaders.

**05.7.** The target config, upload checks, actual private requests and independent D1 query support tooling, contracts, examples and provenance at 3. The documented stop and observed recovery support runbooks and recovery at 3. Official hosted engine build numbers are unavailable in the receipt.

### Flow 06

Test correctness, compatibility, and upgrades.

| Case and host | Artifact | Grade / vector | Change | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 06.1 · local workerd | Rust module with JS glue and generated Rust Worker | R · `3 3 3 3 3 3 3 3` | +0 | 06+ | Two Wrangler releases and a registry toggle exercise both Rust fixtures. The deliberate mismatch returns 422.<br>[compatibility-upgrades](../../../docs/refs/cloudflare/compatibility-upgrades.md)<br>[worker-compat](../../../examples/worker-compat/README.md)<br>[worker-compat](receipts/worker-compat.json) |
| 06.2 · Chromium, Bun, Wasmtime, Node.js via jco | core modules, Preview 1 command, component and transpiled ESM | R · `3 3 3 2 3 3 3 3` | +0 | — | The secondary smoke checks cover their recorded runtime versions. An upgrade verdict needs a baseline and candidate on the same fixtures.<br>[browser-bun](../../../docs/refs/wasm/browser-bun.md) · [wasmtime-preview1](../../../docs/refs/wasm/wasmtime-preview1.md) · [component-compose](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[browser](receipts/browser.json) · [bun](receipts/bun.json) · [wasmtime-preview1](receipts/wasmtime-preview1.json) · [component-compose](receipts/component-compose.json) |
| 06.3 · local workerd | Go/TinyGo core and matching glue | R · `3 3 3 2 3 3 3 3` | +6 | — | Go and TinyGo each passed two compiler/glue pairs across two Wrangler/workerd releases. The two negative controls stopped on a named missing import. The matrix compares inventories and emitted bytes. Same-family cross-version glue swaps remain untested.<br>[go-worker](../../../docs/refs/cloudflare/go-worker.md) · [tinygo-worker](../../../docs/refs/cloudflare/tinygo-worker.md) · [compatibility-upgrades](../../../docs/refs/cloudflare/compatibility-upgrades.md)<br>[go](../../../examples/go/README.md) · [tinygo](../../../examples/tinygo/README.md) · [worker-compat](../../../examples/worker-compat/README.md) · [go_upgrades](../../../tools/go_upgrades.py)<br>[go](receipts/go.json) · [tinygo](receipts/tinygo.json) · [go-upgrades](../../../reports/worker-p0/go-upgrades.json) |
| 06.4 · hosted Workers | staged Worker version and runtime settings | R · `3 3 2 2 3 3 3 3` | +7 | — | Two distinct Rust guest versions ran at the same compatibility date, flags and D1 binding. The staged A/B/A verdict covers code-version promotion and restoration. A date or flag change still needs a controlled experiment.<br>[release-and-observe](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release](../../../examples/worker-release/README.md) · [staging_rollback](../../../tools/staging_rollback.py) · [hosted_rollback](../../../tools/hosted_rollback.py) · [private_staging_probe](../../../tools/private_staging_probe.cjs)<br>[hosted-staging-rollback](../../../reports/worker-p0/hosted-staging-rollback.json) · [staging-provision](../../../reports/worker-p0/staging-provision.json) |

**06.3.** The pinned runner verifies glue and payload digests, executes three HTTP assertions per row and demonstrates the intended rejection at link time. The receipt and runbook identify the failing import and the exact pair to select. Discovery stays at 2 because the upgrade prompt used Rust.

**06.4.** Uploaded bindings, digests, traffic and negative response are checked by a runnable procedure with a verified rollback. Reachability stays at 2 for staged upgrade verification because the upgrade entry points first to the local regression guide.

### Flow 07

Measure and optimize size and performance.

| Case and host | Artifact | Grade / vector | Change | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 07.1 · local workerd | JS baseline, raw core, Binaryen core, and upload bundles | R · `2 3 3 3 3 3 1 3` | +0 | 07+, 03- | The measurement prompt and optimizer control found the raw/optimized/JS comparison. The complete bundle grew even though the core shrank.<br>[measure](../../../docs/refs/guides/measure.md)<br>[benchmark](../../../examples/benchmark/README.md)<br>[benchmark](receipts/benchmark.json) |
| 07.2 · local workerd | JS CPU profile and Rust core with TS | R · `2 3 3 3 3 3 2 3` | +0 | 01+ | The port decision explicitly called for a Worker latency budget. The selected profile-and-port workflow measures the complete request and records the decision.<br>[hot-path-port](../../../docs/refs/cloudflare/hot-path-port.md)<br>[worker-hot-path](../../../examples/worker-hot-path/README.md)<br>[hot-path](receipts/hot-path.json) |
| 07.3 · hosted Workers | upload bundle and production profiles | G · `2 1 2 2 1 2 2 2` | +0 | — | The staging receipt records fixed configuration, traffic and correctness. Hosted CPU profiles, latency distributions and an acceptance budget for porting a hot path remain open.<br>[hot-path-port](../../../docs/refs/cloudflare/hot-path-port.md) · [release-and-observe](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-hot-path](../../../examples/worker-hot-path/README.md)<br>[hosted-staging-rollback](../../../reports/worker-p0/hosted-staging-rollback.json) |
| 07.4 · browser, JS runtimes, Wasmtime | core and component benchmarks | P · `1 1 2 1 1 1 1 2` | +0 | — | Browser, JS runtime and Wasmtime examples prove loading or execution. Equivalent size, startup and throughput measurements remain open.<br>[host-boundaries](../../../docs/refs/wasm/design/host-boundaries.md) · [measure](../../../docs/refs/guides/measure.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md) |

### Flow 08

Diagnose failures and observe production behavior.

| Case and host | Artifact | Grade / vector | Change | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 08.1 · Node.js | valid and truncated core modules and WASI Preview 1 command | R · `3 3 3 3 3 3 3 3` | +0 | 08-, 07- | Startup-failure controls found the binary diagnosis guide. Its Node fixture distinguishes CompileError from LinkError and verifies the correction.<br>[diagnose](../../../docs/refs/guides/diagnose.md)<br>[diagnose](../../../examples/diagnose/README.md)<br>[diagnose](receipts/diagnose.json) |
| 08.2 · local workerd | generated Rust Worker, release package and structured logs | R · `3 3 3 2 3 3 3 3` | +0 | — | Local receipts reproduce generated-entry recovery and correlate the controlled guest failure to the release. The two-build rehearsal also identifies distinct guest digests.<br>[release-and-observe](../../../docs/refs/cloudflare/release-and-observe.md) · [rust-worker](../../../docs/refs/cloudflare/rust-worker.md)<br>[worker-release](../../../examples/worker-release/README.md) · [rust-worker](../../../examples/rust-worker/README.md) · [staging_rollback](../../../tools/staging_rollback.py)<br>[release](receipts/release.json) · [rust-worker](receipts/rust-worker.json) · [entry-recovery](receipts/entry-recovery.json) · [staging-rollback-local](../../../reports/worker-p0/staging-rollback-local.json) · [release](../../../reports/worker-p0/regressions/release.json) |
| 08.3 · WAC, Wasmtime, Node.js via jco | provider and consumer components and generated ESM | R · `3 3 3 2 3 3 3 3` | +0 | — | WAC rejects an incompatible provider, and the replacement works on both hosts. The successful composition prompt did not ask to diagnose the mismatch.<br>[component-compose](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[component-compose](receipts/component-compose.json) |
| 08.4 · hosted Workers | Wasm bundle and operational telemetry | R · `3 3 3 3 3 3 3 3` | +9 | 08+ | B’s version-filtered tail bound the failing request to its Wasm digest and guest_execution stage. A returned HTTP 200 after rollback under a new deployment ID. Broader tracing, alerts and symbolication remain open.<br>[release-and-observe](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release](../../../examples/worker-release/README.md) · [staging_rollback](../../../tools/staging_rollback.py) · [hosted_rollback](../../../tools/hosted_rollback.py) · [private_staging_probe](../../../tools/private_staging_probe.cjs)<br>[hosted-staging-rollback](../../../reports/worker-p0/hosted-staging-rollback.json) · [staging-provision](../../../reports/worker-p0/staging-provision.json) |

**08.4.** A direct incident route, structured error contract, running tail collector, diagnosed failure and verified recovery satisfy all eight criteria for this incident. The earlier deployed-500 selection pair already earned discovery 3.

### Flow 09

Secure the host–guest boundary and supply chain.

| Case and host | Artifact | Grade / vector | Change | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 09.1 · local workerd, Node.js | raw core module, allowlist, and packaged JS/Wasm | R · `3 3 3 3 3 3 3 3` | +0 | 09+ | A third-party guest request selected pre-start import checks, bounded input and packaged-file verification. The local fixture exercises allows, denials and digest mismatches.<br>[guest-capabilities](../../../docs/refs/cloudflare/guest-capabilities.md)<br>[worker-security](../../../examples/worker-security/README.md)<br>[security](receipts/security.json) |
| 09.2 · Wasmtime | WASI Preview 1 command and store resource policies | G · `2 1 2 2 1 2 2 2` | +0 | — | The Preview 1 command runs with zero preopens. Store limits, fuel and denied file access still require boundary tests.<br>[host-boundaries](../../../docs/refs/wasm/design/host-boundaries.md) · [wasmtime-preview1](../../../docs/refs/wasm/wasmtime-preview1.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[wasmtime-preview1](receipts/wasmtime-preview1.json) |
| 09.3 · Chromium | served core module with shared memory | P · `2 2 2 2 2 2 1 2` | +0 | — | Browser isolation and shared-memory fallback ran locally. A threaded guest resource policy remains partial.<br>[browser-bun](../../../docs/refs/wasm/browser-bun.md) · [host-boundaries](../../../docs/refs/wasm/design/host-boundaries.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[browser](receipts/browser.json) |
| 09.4 · hosted Workers, cross-host build chain | packaged dependency provenance | P · `2 2 2 2 1 2 1 2` | +0 | — | The local verifier catches an altered bundle and the staging record associates package digests with the deployed versions. A trusted signer and enforced dependency provenance in the delivery path remain open.<br>[guest-capabilities](../../../docs/refs/cloudflare/guest-capabilities.md) · [release-and-observe](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-security](../../../examples/worker-security/README.md) · [worker-release](../../../examples/worker-release/README.md)<br>[security](receipts/security.json) · [hosted-staging-rollback](../../../reports/worker-p0/hosted-staging-rollback.json) |

### Flow 10

Deploy, operate, and roll back.

| Case and host | Artifact | Grade / vector | Change | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 10.1 · local workerd | packaged Rust Worker and reused local D1 directory | R · `3 3 3 3 3 3 3 3` | +0 | 10+, 06- | Distinct local Rust builds reproduced A → B → A and restored A could read B’s row after the additive migration. The legacy configuration-switch rehearsal also passed its regression check.<br>[release-and-observe](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release](../../../examples/worker-release/README.md) · [staging_rollback](../../../tools/staging_rollback.py)<br>[release](receipts/release.json) · [staging-rollback-local](../../../reports/worker-p0/staging-rollback-local.json) · [release](../../../reports/worker-p0/regressions/release.json) |
| 10.2 · hosted Workers | upload bundle, deployment version, traffic and D1 | R · `3 3 3 2 3 3 3 3` | +8 | — | Three 100% deployments returned 200, controlled 500, and 200. After rollback an independent deployment query found the original A version, and direct SQL confirmed both migrations and the B writer marker.<br>[release-and-observe](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release](../../../examples/worker-release/README.md) · [staging_rollback](../../../tools/staging_rollback.py) · [hosted_rollback](../../../tools/hosted_rollback.py) · [private_staging_probe](../../../tools/private_staging_probe.cjs)<br>[hosted-staging-rollback](../../../reports/worker-p0/hosted-staging-rollback.json) · [staging-provision](../../../reports/worker-p0/staging-provision.json) |
| 10.3 · browser, other serverless hosts, standalone Wasm hosts | released Wasm and host-specific packaging | Gap · `0 0 0 0 0 0 0 0` | +0 | — | The secondary-host fixtures stop at execution. Releasing a version and restoring an earlier one on those hosts has no guide or rehearsal.<br>[hosts](../../../docs/refs/wasm/hosts.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md) |

**10.2.** The release route leads directly to the staging procedure. Target validation, packaged inputs, stop conditions, tail correlation, traffic and SQL readback support the seven operational criteria at 3. The D1 rollback prompt did not establish selection specifically for hosted staging.
