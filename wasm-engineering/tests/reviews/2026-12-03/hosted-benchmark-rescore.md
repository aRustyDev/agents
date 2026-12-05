# Installed workflow review after the hosted four-language benchmark

The installed skill scores **839/984 (85.3%)**, up 15 points. Recorded execution covers **33 of 41 cases**. Two cases gained execution credit. They cover language choice on a hosted Worker and measurement of its deployed alternatives. Six of the seven hosted cases now have executable evidence. The remaining hosted case concerns trust in the package producer. [Scoring criteria](../../CRITERIA.md) · [Previous installed assessment](post-p0-installed-review.md) · [Installed input hashes](hosted-benchmark-inputs.json)

## What the hosted trial establishes

All four implementations scanned the same 533-byte and 146,381-byte inputs and returned the expected 4 and 1,025 matches. The offline verifier checked the 272 stored responses against the output oracle, matched each to its deployed version and CPU event, and recomputed the frozen budget gates. The receipt also records upload sizes and confirms restoration of the earlier Worker and its D1 row. Each implementation contributed four first scans and 32 warm scans per payload. The timed client issued one request at a time through a private service binding. Every Wasm request created an instance and copied the input. Reported throughput uses the sum of timed client request durations and excludes the inter-request pause. [Frozen protocol](../../../examples/worker-hot-path/hosted/protocol.json) · [Raw requests, versions and decision](../../../reports/worker-p0/hosted-hot-path.json) · [Runnable example](../../../examples/worker-hot-path/README.md)

Wrangler 4.170.0 packaged a JS baseline, Rust 1.100.1 targeting `wasm32-unknown-unknown`, Go 1.27.4 targeting `js/wasm`, and a TinyGo 0.45.0 `wasm` reactor. Each Go guest used its matching JS glue. The compatibility date was 2026-12-01. The preflight used workerd 1.20261129.1 locally. The hosted receipt identifies the deployed versions and records no hosted engine build number. [Preflight and versions](../../../reports/worker-p0/hosted-hot-path.json)

| Variant | Small warm CPU / latency p95 (ms) | Large warm CPU / latency p95 (ms) | First large latency p95 (ms) | Absolute budgets |
| --- | --- | --- | --- | --- |
| JavaScript | 0 / 153.2 | 2 / 135.1 | 666.1 | Missed first latency |
| Rust | 0 / 126.6 | 6 / 136.1 | 127.8 | Met all |
| Go | 6 / 130.9 | 15 / 137.0 | 573.5 | Missed large warm CPU and first latency |
| TinyGo | 0 / 127.7 | 4 / 138.9 | 131.0 | Met all |

The protocol allowed 10 ms warm CPU p95 for each size, 200/350 ms small/large warm latency, and 500 ms first large latency. A port needed to save at least 1 ms and 20% of large warm CPU, improve large warm latency by at least 10%, and keep small warm latency within 110% of JS. **No port qualified.** JS also missed its first-request budget. With four first scans, nearest-rank p95 is the maximum. Two JS first scans exceeded 500 ms. The slowest was the 24th scan on its isolate. The separate 10-second JS profile yielded one idle sample of 1 ms across a window with 898 validated requests. Attribution of the delay remains open. [Porting guide](../../../docs/refs/cloudflare/hot-path-port.md) · [Hosted JS pprof](../../../reports/worker-p0/hosted-hot-path.pprof.gz)

Two early readiness attempts and one trial missing 13 version-matched CPU events were excluded. Each recorded restoration. The accepted run paced requests and joined every recorded CPU event using the trial label and serving version. Offline checks reproduced the decision and decoded the profile. Runtime observations and the 10 positive and 10 nearby fresh-chat selections were reused. The installed entry and selected paths still match. The benchmark-specific hosted prompts have yet to be tested, so discovery stays at 2 on the two upgraded cases. [Incomplete trial](../../../reports/worker-p0/hot-path-tail-attempt.json) · [Fresh-chat routing evidence](d1-routing-selection.json)

## Workflow scores

Each case has eight criteria worth three points each. R denotes recorded execution, G actionable guidance, P partial coverage, and Gap an uncovered outcome. Counts refer to distinct reviewed cases.

| Workflow | Prior | Current | Change | R / G / P / Gap |
| --- | --- | --- | --- | --- |
| [01 · Decide whether to use Wasm and choose a toolchain](#flow-01) | 53/72 | 59/72 | +6 | 2 / 1 / 0 / 0 |
| [02 · Compile, link, package, and reproduce a build](#flow-02) | 88/96 | 88/96 | +0 | 4 / 0 / 0 / 0 |
| [03 · Inspect and transform artifacts](#flow-03) | 78/96 | 78/96 | +0 | 3 / 0 / 1 / 0 |
| [04 · Design interfaces and compose modules or components](#flow-04) | 63/72 | 63/72 | +0 | 2 / 1 / 0 / 0 |
| [05 · Integrate with a host and manage execution](#flow-05) | 175/192 | 175/192 | +0 | 8 / 0 / 0 / 0 |
| [06 · Test correctness, compatibility, and upgrades](#flow-06) | 92/96 | 92/96 | +0 | 4 / 0 / 0 / 0 |
| [07 · Measure and optimize size and performance](#flow-07) | 67/96 | 76/96 | +9 | 3 / 0 / 1 / 0 |
| [08 · Diagnose failures and observe production behavior](#flow-08) | 94/96 | 94/96 | +0 | 4 / 0 / 0 / 0 |
| [09 · Secure the host–guest boundary and supply chain](#flow-09) | 67/96 | 67/96 | +0 | 1 / 1 / 2 / 0 |
| [10 · Deploy, operate, and roll back](#flow-10) | 47/72 | 47/72 | +0 | 2 / 0 / 0 / 1 |
| **All ten** | 824/984 | 839/984 | +15 | 33 / 3 / 4 / 1 |

## Criterion totals

| Criterion (123 possible each) | Prior | Current | Change |
| --- | --- | --- | --- |
| Tooling | 102 | 104 | +2 |
| Contracts | 105 | 108 | +3 |
| Reachability | 111 | 112 | +1 |
| Discoverability | 93 | 93 | +0 |
| Examples | 103 | 106 | +3 |
| Runbooks | 106 | 108 | +2 |
| Recovery | 93 | 95 | +2 |
| Evidence | 111 | 113 | +2 |

## Host coverage matrix

Multi-host cases appear under each applicable host. Case 01.2 moved from the generic Cloudflare Workers label to hosted Workers because the new receipt identifies the actual host. The prior hosted-only group scored 120/144 across six cases. The prior scores shown below group the same case IDs as the current column, including 01.2 in both hosted totals. WAC is a build context.

| Host or build context | Cases | Prior, same cases | Current | R / G / P / Gap | Discovery 3 |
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
| cross-host build chain | 1 | 14/24 | 14/24 | 0 / 0 / 1 / 0 | 0 |
| hosted Workers | 7 | 137/168 | 152/168 | 6 / 0 / 1 / 0 | 1 |
| local workerd | 14 | 321/336 | 321/336 | 14 / 0 / 0 / 0 | 9 |
| multiple hosts | 1 | 10/24 | 10/24 | 0 / 0 / 1 / 0 | 0 |
| other serverless hosts | 1 | 0/24 | 0/24 | 0 / 0 / 0 / 1 | 0 |
| standalone Wasm hosts | 2 | 13/48 | 13/48 | 0 / 1 / 0 / 1 | 0 |

## Artifact coverage matrix

Each case has one primary artifact family. All rows together cover 41 cases. The language-choice outcome belongs to core and JS glue, and the timing and CPU decision belongs to performance measurements. The case tables below identify the concrete artifacts and their hosts.

| Artifact family | Cases | Prior, same cases | Current | R / G / P / Gap | Discovery 3 |
| --- | --- | --- | --- | --- | --- |
| Component and bindings | 5 | 117/120 | 117/120 | 5 / 0 / 0 / 0 | 2 |
| Core and JS glue | 7 | 141/168 | 147/168 | 6 / 1 / 0 / 0 | 1 |
| Core binary transformation | 2 | 31/48 | 31/48 | 1 / 0 / 1 / 0 | 0 |
| Guest and package policy | 4 | 67/96 | 67/96 | 1 / 1 / 2 / 0 | 1 |
| Inspection inputs | 2 | 48/48 | 48/48 | 2 / 0 / 0 / 0 | 2 |
| JS bundle and Wasm sidecar | 1 | 19/24 | 19/24 | 1 / 0 / 0 / 0 | 0 |
| Multi-host smoke suite | 1 | 23/24 | 23/24 | 1 / 0 / 0 / 0 | 0 |
| Other release package | 1 | 0/24 | 0/24 | 0 / 0 / 0 / 1 | 0 |
| Performance measurements | 5 | 90/120 | 99/120 | 4 / 0 / 1 / 0 | 3 |
| Target or host decision | 1 | 13/24 | 13/24 | 0 / 1 / 0 / 0 | 0 |
| WASI command | 2 | 42/48 | 42/48 | 2 / 0 / 0 / 0 | 1 |
| Worker and D1 | 2 | 48/48 | 48/48 | 2 / 0 / 0 / 0 | 2 |
| Worker deployment and telemetry | 4 | 92/96 | 92/96 | 4 / 0 / 0 / 0 | 1 |
| Worker package | 4 | 93/96 | 93/96 | 4 / 0 / 0 / 0 | 2 |

## Remaining gaps in priority order

The hosted port decision closes the previous P0 for this workload and service binding. The only case still graded Gap is release and recovery beyond Workers. For that broad case the suggested first fixture covers a browser origin. Other release targets would require their own evidence.

**1. P0 · Verify the producer of the deployed Worker package** (09.1, 09.4). Six of seven hosted cases have executable evidence. The seventh binds bytes to a version but has only partial evidence of who produced the upload. Pin the trusted issuer and producer identity. Verify a signed manifest covering the final JS, glue and Wasm before upload. Reject altered bytes and a valid signature from an unexpected identity before deployment. Record the accepted manifest digest and its staged Worker version.

**2. P1 · Explain the JavaScript first-request budget miss** (01.1, 01.2, 07.2, 07.3, 08.4). Two of four first JS scans exceeded 500 ms. The slowest ran on an isolate serving its 24th scan. The profile supplied no application frame. Predeclare the request count and analysis. Repeat first and warm scans on the same path with a matched no-op control, recording isolate ordinal, location, request CPU and end-to-end latency. Report the uncertainty around the first-request tail. Collect a separate profile with workload frames or record an inconclusive attribution. Reapply the original port gates to a comparable cohort.

**3. P1 · Exercise a hosted compatibility change and a partial D1 rollout** (05.7, 06.4, 08.4, 10.2). The staging receipts used fixed compatibility settings and 100% traffic assignments. Mixed-version readers and writers have a separate failure mode. Vary one compatibility date or flag with the package fixed and verify the oracle. Separately observe both Rust versions serving a partial rollout, exercise old and new readers and writers against the expanded D1 schema, restore traffic and verify retained rows. Exercise the incompatible-schema stop on a disposable database.

**4. P1 · Prove a release and recovery on one secondary host** (10.3). This is the only lane graded Gap. Browser loading and component invocation receipts end before release and restoration. Serve two immutable JS/Wasm pairs on a local browser origin. Observe A, activate B, reject an intentionally mixed cached loader and guest, then restore A and verify the version pair and response. Keep other hosts open.

**5. P1 · Test enforced guest capabilities and resource limits** (09.2). The Wasmtime smoke test opens no directories. It supplies no denied filesystem operation or exhausted execution budget. Pin a Wasmtime host and guest. Record an allowed read with a preopen, a denied read without it, and the resulting stop on a configured fuel or memory limit. Verify the host accepts a subsequent healthy request.

**6. P2 · Exercise boundary ownership and component version evolution** (04.2, 04.3, 05.6). The Workers ABI example is exercised, while the secondary-host ownership and WIT cases are mostly scalar. Use a string or list plus an owned or borrowed resource. Verify cleanup on success and error in the JS and component hosts. Reject an incompatible provider version, then run a compatible replacement.

**7. P2 · Extend upgrade and target selection beyond the tested pins** (01.3, 05.4, 05.5b, 06.2, 06.3). The secondary suites test individual runtime versions. The Go/TinyGo matrix crosses each compiler and its matched glue with two Wrangler versions, and its negative controls cross language families. Choose one secondary runtime and test the same fixture before and after a version change. Record the target selection rule, tool versions and earliest divergent phase. For a Preview 2 claim, pin the world and demonstrate its declared imports in the target host. For Go/TinyGo, test same-family glue revisions in a fixed runtime and record the result.

**8. P2 · Verify binary rewrites and guest source-level diagnosis** (03.2, 03.4, 08.1, 08.2, 08.4). Existing evidence covers optimizer output and a request-correlated Rust error. A controlled instruction rewrite and a symbolicated guest failure still lack receipts. Make a small WAT edit on an owned fixture, compare imports and exports, validate both modules and run an equivalence oracle. Preserve the corresponding debug metadata and map a controlled guest failure to source.

**9. P2 · Measure secondary hosts and browser concurrency** (05.3, 07.4, 09.3). Browser isolation and fallback are covered. Thread execution and non-Workers request costs have separate acceptance conditions. Run real browser workers with shared memory, deterministic results, bounded concurrency and a fallback. On a named secondary runtime compare equivalent JS and Wasm workloads, preserving size, startup and steady-state measurements.

**10. P2 · Broaden build, binding and prompt coverage** (01.2, 02.1, 02.2, 05.1, 05.5b, 06.3, 10.2, 07.3). One build platform and a private D1-backed Rust Worker bound the portability claim. The earlier prompt set did not specifically target Go/TinyGo upgrades or a hosted staging rollback. Compare identical pinned builds in two clean build environments, or add a distinct binding with a failing write and a successful reopen. Add fresh positive/nearby pairs for Go/TinyGo upgrade selection and hosted rollback versus local restart before increasing discovery scores. Add a distinct hosted four-language choice versus a local JS/Rust benchmark prompt pair.

## Case scores and evidence

Vectors give tooling, contracts, reachability, discoverability, examples, runbooks, recovery and evidence, in that order. The case notes cite the installed guide, fixture and observed result. A plus or minus after a flow ID identifies its historical positive or nearby routing prompt.

### Flow 01

**Decide whether to use Wasm and choose a toolchain.** Case 01.2 rises from 17 to 23. The runnable comparison validates a predeclared contract, demonstrates correct and disqualifying outcomes, and verifies recovery after a missing trace. The one-hop porting guide identifies the example by its skill-relative path. The local JS/Rust case 01.1 retains its original receipt and score. The new comparison excludes generated Rust handlers, other access paths and guest reuse. [Flow criteria and test](../../flows/01-decide-and-choose.md)

| Case and host | Artifact | Grade and vector | Points gained | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 01.1 · local workerd | TypeScript baseline and Rust wasm32 core plus TypeScript | R · `3 3 3 3 3 3 2 3` | +0 | 01+ | The UTF-8 port decision uses a sampled CPU profile, two payload sizes and explicit end-to-end latency budgets.<br>[hot-path-port.md](../../../docs/refs/cloudflare/hot-path-port.md)<br>[worker-hot-path example](../../../examples/worker-hot-path/README.md)<br>[hot-path.json](receipts/hot-path.json) |
| 01.2 · hosted Workers | JS Worker and Rust, Go or TinyGo core with a TypeScript handler and compiler glue where required | R · `3 3 3 2 3 3 3 3` | +6 | — | Four pinned implementations returned equal results for the same bytes. Rust and TinyGo passed the absolute budgets. All three ports missed the required large-request CPU and latency improvements. JS exceeded the first-request limit. The decision applies to request-local guests on this service binding. A generated Rust handler is a separate architecture.<br>[hot-path-port.md](../../../docs/refs/cloudflare/hot-path-port.md)<br>[worker-hot-path example](../../../examples/worker-hot-path/README.md) · [protocol.json](../../../examples/worker-hot-path/hosted/protocol.json) · [hosted_hot_path.py](../../../tools/hosted_hot_path.py)<br>[hosted-hot-path.json](../../../reports/worker-p0/hosted-hot-path.json) · [hot-path-tail-attempt.json](../../../reports/worker-p0/hot-path-tail-attempt.json) |
| 01.3 · browser, JS runtimes, standalone Wasm hosts | core, WASI, or component target selection | G · `2 1 2 2 1 2 1 2` | +0 | — | Host and compiler selection tables give decision checks. The Node/Deno fixture covers one import-free core.<br>[hosts.md](../../../docs/refs/wasm/hosts.md) · [toolchains.md](../../../docs/refs/wasm/toolchains.md)<br>[js-host-probes.md](../../../docs/refs/wasm/refined/js-host-probes.md)<br>[js-host-probes.json](receipts/js-host-probes.json) |

### Flow 02

**Compile, link, package, and reproduce a build.** The new preflight verifies the uploaded packages for this trial. The local compiler/glue matrix and Rust clean-build fixtures supply the build evidence. Rebuilding the same inputs on a second independent build host remains open. [Flow criteria and test](../../flows/02-build-and-package.md)

| Case and host | Artifact | Grade and vector | Points gained | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 02.1 · local workerd | Go and TinyGo core modules and TypeScript glue | R · `3 3 3 2 3 3 2 3` | +0 | — | Both compiler versions for each language produced loaders and Wasm packages. The wrapper checks the distributed glue hash and packaged guest bytes across two Wrangler versions. Same-input clean rebuilds on independent build machines remain open.<br>[go-worker.md](../../../docs/refs/cloudflare/go-worker.md) · [tinygo-worker.md](../../../docs/refs/cloudflare/tinygo-worker.md) · [compatibility-upgrades.md](../../../docs/refs/cloudflare/compatibility-upgrades.md)<br>[go example](../../../examples/go/README.md) · [tinygo example](../../../examples/tinygo/README.md) · [worker-compat example](../../../examples/worker-compat/README.md) · [go_upgrades.py](../../../tools/go_upgrades.py)<br>[go.json](receipts/go.json) · [tinygo.json](receipts/tinygo.json) · [go-upgrades.json](../../../reports/worker-p0/go-upgrades.json) |
| 02.2 · local workerd | Rust library and TypeScript, generated Rust Worker | R · `3 3 3 3 3 3 3 3` | +0 | 02+, 02- | Both sides of the pair distinguish Rust library glue from a generated Rust fetch entry. The clean-build matrix compares both packages.<br>[compatibility-upgrades.md](../../../docs/refs/cloudflare/compatibility-upgrades.md) · [rust-module-worker.md](../../../docs/refs/cloudflare/rust-module-worker.md) · [rust-worker.md](../../../docs/refs/cloudflare/rust-worker.md)<br>[worker-compat example](../../../examples/worker-compat/README.md)<br>[worker-compat.json](receipts/worker-compat.json) |
| 02.3 · Bun | emitted JavaScript and hashed Wasm asset | R · `2 3 3 2 3 2 1 3` | +0 | — | Bun ran the source import and emitted bundle, and the sidecar bytes matched the input.<br>[browser-bun.md](../../../docs/refs/wasm/browser-bun.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[bun.json](receipts/bun.json) |
| 02.4 · Wasmtime, Node.js via jco | WAT/WIT sources, component binary, ESM and core modules | R · `3 3 3 2 3 3 3 3` | +0 | — | The component fixture builds native and jco artifacts. The composition prompt covered wiring and invoking the export, rather than reproducing the full packaging process.<br>[component-compose.md](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[component-compose.json](receipts/component-compose.json) |

### Flow 03

**Inspect and transform artifacts.** The new benchmark leaves the binary transformation cases as assessed. The existing Binaryen comparison preserves a stated contract. A hand-edited instruction rewrite with a behavioral oracle still needs a fixture. [Flow criteria and test](../../flows/03-inspect-and-transform.md)

| Case and host | Artifact | Grade and vector | Points gained | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 03.1 · Node.js | valid core, malformed core, WASI Preview 1 command | R · `3 3 3 3 3 3 3 3` | +0 | 03+ | The core-inspection request found the diagnostic guide whose Node fixture distinguishes malformed bytes from a missing callable and records the validation offset.<br>[diagnose.md](../../../docs/refs/guides/diagnose.md)<br>[diagnose example](../../../examples/diagnose/README.md)<br>[diagnose.json](receipts/diagnose.json) |
| 03.2 · local workerd | raw and Binaryen-transformed core module | R · `2 3 3 2 3 3 2 3` | +0 | — | The optimizer fixture compares contract inventories and checks responses. Cost measurement alone leaves the transform verification route untested.<br>[hot-path-port.md](../../../docs/refs/cloudflare/hot-path-port.md) · [measure.md](../../../docs/refs/guides/measure.md)<br>[worker-hot-path example](../../../examples/worker-hot-path/README.md)<br>[hot-path.json](receipts/hot-path.json) |
| 03.3 · Wasmtime, Node.js via jco | component binary and emitted core modules | R · `3 3 3 2 3 3 3 3` | +0 | — | The fixture checks the composed world and jco sidecar kinds. No prompt asks to inspect both representations.<br>[component-compose.md](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[component-compose.json](receipts/component-compose.json) |
| 03.4 · multiple hosts | arbitrary hand-edited Wasm binary | P · `1 1 2 1 1 1 1 2` | +0 | — | Binary structure and validation are documented. A hand-edited rewrite with behavioral and metadata checks is missing.<br>[diagnose.md](../../../docs/refs/guides/diagnose.md)<br>[diagnose example](../../../examples/diagnose/README.md)<br>[diagnose.json](receipts/diagnose.json) |

### Flow 04

**Design interfaces and compose modules or components.** Request-local copies are part of the benchmark timing. Its output oracle never exercises borrowed component resources or a browser ownership failure. Those assertions still rely on their dedicated fixtures or guidance. [Flow criteria and test](../../flows/04-interface-and-compose.md)

| Case and host | Artifact | Grade and vector | Points gained | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 04.1 · local workerd | Rust core and TypeScript ABI | R · `3 3 3 3 3 3 3 3` | +0 | 04+ | The local ABI fixture exercises UTF-8 transfers, a stale view after memory growth, cleanup on error and overlapping requests.<br>[worker-abi.md](../../../docs/refs/cloudflare/worker-abi.md)<br>[worker-abi example](../../../examples/worker-abi/README.md)<br>[worker-abi.json](receipts/worker-abi.json) |
| 04.2 · Wasmtime, Node.js via jco | native component and ESM with core modules | R · `3 3 3 3 3 3 3 3` | +0 | 04- | The component side of the ABI/composition pair identifies WAC wiring and invocation in Wasmtime or Node. The fixture also rejects the wrong provider signature.<br>[component-compose.md](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[component-compose.json](receipts/component-compose.json) |
| 04.3 · browser, JS runtimes | core module and JS glue | G · `2 1 2 2 2 2 2 2` | +0 | — | Scalar imports and a view-growth probe cover part of this case. The generic ownership control gives no browser-specific ownership evidence.<br>[abi-memory.md](../../../docs/refs/wasm/design/abi-memory.md) · [hosts.md](../../../docs/refs/wasm/hosts.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md) · [js-host-probes.md](../../../docs/refs/wasm/refined/js-host-probes.md)<br>[browser.json](receipts/browser.json) · [bun.json](receipts/bun.json) · [js-host-probes.json](receipts/js-host-probes.json) |

### Flow 05

**Integrate with a host and manage execution.** The four deployed packages provide additional host invocation evidence for 05.7. The local restart, component host and browser isolation assertions retain their own receipts. Cross-request guest reuse is open. [Flow criteria and test](../../flows/05-host-integration.md)

| Case and host | Artifact | Grade and vector | Points gained | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 05.1 · local workerd | Go/TinyGo and Rust core with JS/TS, generated Rust Worker | R · `3 3 3 2 3 3 2 3` | +0 | — | The Go and TinyGo module fixtures served 24 correct requests across eight workerd configurations. The two cross-family swaps failed at instantiation. Earlier local Rust receipts cover the other artifacts in this case.<br>[go-worker.md](../../../docs/refs/cloudflare/go-worker.md) · [tinygo-worker.md](../../../docs/refs/cloudflare/tinygo-worker.md) · [rust-module-worker.md](../../../docs/refs/cloudflare/rust-module-worker.md) · [rust-worker.md](../../../docs/refs/cloudflare/rust-worker.md) · [compatibility-upgrades.md](../../../docs/refs/cloudflare/compatibility-upgrades.md)<br>[go example](../../../examples/go/README.md) · [tinygo example](../../../examples/tinygo/README.md) · [rust-module example](../../../examples/rust-module/README.md) · [rust-worker example](../../../examples/rust-worker/README.md) · [worker-compat example](../../../examples/worker-compat/README.md) · [go_upgrades.py](../../../tools/go_upgrades.py)<br>[go.json](receipts/go.json) · [tinygo.json](receipts/tinygo.json) · [rust-module.json](receipts/rust-module.json) · [rust-worker.json](receipts/rust-worker.json) · [go-upgrades.json](../../../reports/worker-p0/go-upgrades.json) |
| 05.2 · local workerd | generated Rust Worker and local D1 binding | R · `3 3 3 3 3 3 3 3` | +0 | 05+, 10- | The fixed-version local restart fixture preserved the row in D1 and rejected malformed writes. The hosted result separately covers switching Worker versions.<br>[rust-worker-d1.md](../../../docs/refs/cloudflare/rust-worker-d1.md)<br>[rust-worker-d1 example](../../../examples/rust-worker-d1/README.md)<br>[rust-worker-d1.json](receipts/rust-worker-d1.json) · [rust-worker-d1.json](../../../reports/worker-p0/regressions/rust-worker-d1.json) |
| 05.3 · Chromium, Bun | import-bearing core module and JS, with browser shared variant or bundled Bun asset | R · `2 3 3 2 3 3 2 3` | +0 | — | Chromium ran isolated and fallback streaming paths. Bun ran the source and packaged sidecar. Neither route was prompted.<br>[browser-bun.md](../../../docs/refs/wasm/browser-bun.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[browser.json](receipts/browser.json) · [bun.json](receipts/bun.json) |
| 05.4 · Node.js, Deno | import-free core module and JS/TS loader | R · `2 3 3 2 2 2 2 3` | +0 | — | Node loaded the core through two import paths. Deno type-checked and ran it. The core has no host imports.<br>[hosts.md](../../../docs/refs/wasm/hosts.md)<br>[js-host-probes.md](../../../docs/refs/wasm/refined/js-host-probes.md)<br>[js-host-probes.json](receipts/js-host-probes.json) |
| 05.5a · Node.js | WASI Preview 1 core command | R · `3 3 3 2 3 3 3 3` | +0 | — | Node linked the Preview 1 import and started the command. The standalone control explicitly named Wasmtime.<br>[diagnose.md](../../../docs/refs/guides/diagnose.md) · [hosts.md](../../../docs/refs/wasm/hosts.md)<br>[diagnose example](../../../examples/diagnose/README.md)<br>[diagnose.json](receipts/diagnose.json) |
| 05.5b · Wasmtime | WASI Preview 1 core command | R · `2 3 3 3 2 2 1 3` | +0 | 05- | The standalone control selected the Wasmtime command guide. Its recorded command exits zero with no preopens.<br>[wasmtime-preview1.md](../../../docs/refs/wasm/wasmtime-preview1.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[wasmtime-preview1.json](receipts/wasmtime-preview1.json) |
| 05.6 · Wasmtime, Node.js via jco | native component and ESM with core modules | R · `3 3 3 3 3 3 3 3` | +0 | 04- | The component prompt asks to verify the resulting export and the answer identifies both native and JavaScript invocation. The receipt checks the same result through both entry points.<br>[component-compose.md](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[component-compose.json](receipts/component-compose.json) |
| 05.7 · hosted Workers | Worker upload bundle and runtime settings | R · `3 3 3 2 3 3 3 3` | +0 | — | Both hosted Rust versions exposed the expected guest identity through a private service binding. Wrangler confirmed their D1 binding and runtime settings. Restored A read the B-written row. The common TS handler also served the JS, Rust, Go and TinyGo packages with the expected version and scan output.<br>[release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release example](../../../examples/worker-release/README.md) · [staging_rollback.py](../../../tools/staging_rollback.py) · [hosted_rollback.py](../../../tools/hosted_rollback.py) · [private_staging_probe.cjs](../../../tools/private_staging_probe.cjs)<br>[hosted-staging-rollback.json](../../../reports/worker-p0/hosted-staging-rollback.json) · [staging-provision.json](../../../reports/worker-p0/staging-provision.json) · [hosted-hot-path.json](../../../reports/worker-p0/hosted-hot-path.json) |

### Flow 06

**Test correctness, compatibility, and upgrades.** The hosted measurement fixes the Wrangler and compatibility settings. The local compiler/glue upgrade matrix still supplies the version-change evidence for 06.3. A hosted compatibility-date or flag change requires a controlled comparison. [Flow criteria and test](../../flows/06-test-and-upgrade.md)

| Case and host | Artifact | Grade and vector | Points gained | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 06.1 · local workerd | Rust module with JS glue and generated Rust Worker | R · `3 3 3 3 3 3 3 3` | +0 | 06+ | Two Wrangler releases and a registry toggle exercise both Rust fixtures. The deliberate mismatch returns 422.<br>[compatibility-upgrades.md](../../../docs/refs/cloudflare/compatibility-upgrades.md)<br>[worker-compat example](../../../examples/worker-compat/README.md)<br>[worker-compat.json](receipts/worker-compat.json) |
| 06.2 · Chromium, Bun, Wasmtime, Node.js via jco | core modules, Preview 1 command, component and transpiled ESM | R · `3 3 3 2 3 3 3 3` | +0 | — | The secondary smoke checks cover their recorded runtime versions. An upgrade verdict needs a baseline and candidate on the same fixtures.<br>[browser-bun.md](../../../docs/refs/wasm/browser-bun.md) · [wasmtime-preview1.md](../../../docs/refs/wasm/wasmtime-preview1.md) · [component-compose.md](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[browser.json](receipts/browser.json) · [bun.json](receipts/bun.json) · [wasmtime-preview1.json](receipts/wasmtime-preview1.json) · [component-compose.json](receipts/component-compose.json) |
| 06.3 · local workerd | Go/TinyGo core and matching glue | R · `3 3 3 2 3 3 3 3` | +0 | — | Go and TinyGo each passed two compiler/glue pairs across two Wrangler/workerd releases. The two negative controls stopped on a named missing import. The matrix compares inventories and emitted bytes. Same-family cross-version glue swaps remain untested.<br>[go-worker.md](../../../docs/refs/cloudflare/go-worker.md) · [tinygo-worker.md](../../../docs/refs/cloudflare/tinygo-worker.md) · [compatibility-upgrades.md](../../../docs/refs/cloudflare/compatibility-upgrades.md)<br>[go example](../../../examples/go/README.md) · [tinygo example](../../../examples/tinygo/README.md) · [worker-compat example](../../../examples/worker-compat/README.md) · [go_upgrades.py](../../../tools/go_upgrades.py)<br>[go.json](receipts/go.json) · [tinygo.json](receipts/tinygo.json) · [go-upgrades.json](../../../reports/worker-p0/go-upgrades.json) |
| 06.4 · hosted Workers | staged Worker version and runtime settings | R · `3 3 2 2 3 3 3 3` | +0 | — | Two distinct Rust guest versions ran at the same compatibility date, flags and D1 binding. The staged A/B/A verdict covers code-version promotion and restoration. A date or flag change still needs a controlled experiment. The four-language trial also kept the compatibility date fixed.<br>[release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release example](../../../examples/worker-release/README.md) · [staging_rollback.py](../../../tools/staging_rollback.py) · [hosted_rollback.py](../../../tools/hosted_rollback.py) · [private_staging_probe.cjs](../../../tools/private_staging_probe.cjs)<br>[hosted-staging-rollback.json](../../../reports/worker-p0/hosted-staging-rollback.json) · [staging-provision.json](../../../reports/worker-p0/staging-provision.json) · [hosted-hot-path.json](../../../reports/worker-p0/hosted-hot-path.json) |

### Flow 07

**Measure and optimize size and performance.** Case 07.3 rises from 14 to 23. The guide takes the reader from the port decision to the staging commands. The frozen contract, negative trace handling, oracle, offline replay and verified restoration support the seven scores of 3. The preserved profile supports capture only. Per-request CPU events support the budget comparison. Local profiling case 07.2 and secondary-host case 07.4 retain their own evidence. [Flow criteria and test](../../flows/07-measure-and-optimize.md)

| Case and host | Artifact | Grade and vector | Points gained | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 07.1 · local workerd | JS baseline, raw core, Binaryen core, and upload bundles | R · `2 3 3 3 3 3 1 3` | +0 | 07+, 03- | The measurement prompt and optimizer control found the raw/optimized/JS comparison. The complete bundle grew even though the core shrank.<br>[measure.md](../../../docs/refs/guides/measure.md)<br>[benchmark example](../../../examples/benchmark/README.md)<br>[benchmark.json](receipts/benchmark.json) |
| 07.2 · local workerd | JS CPU profile and Rust core with TS | R · `2 3 3 3 3 3 2 3` | +0 | 01+ | The port decision explicitly called for a Worker latency budget. The selected profile-and-port workflow measures the complete request and records the decision.<br>[hot-path-port.md](../../../docs/refs/cloudflare/hot-path-port.md)<br>[worker-hot-path example](../../../examples/worker-hot-path/README.md)<br>[hot-path.json](receipts/hot-path.json) |
| 07.3 · hosted Workers | Four Worker upload bundles, per-request CPU events, client latency samples and a separate JS pprof | R · `3 3 3 2 3 3 3 3` | +9 | — | The offline replay matched 272 timed responses to their expected bytes, counts and versioned CPU events. It reproduced the percentiles and budget decision. An earlier run stopped on missing trace events and restored staging. The completed run checked full trace coverage and recovery. The separate 10-second JS profile contained one idle sample.<br>[hot-path-port.md](../../../docs/refs/cloudflare/hot-path-port.md) · [release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-hot-path example](../../../examples/worker-hot-path/README.md) · [protocol.json](../../../examples/worker-hot-path/hosted/protocol.json) · [hosted_hot_path.py](../../../tools/hosted_hot_path.py)<br>[hosted-staging-rollback.json](../../../reports/worker-p0/hosted-staging-rollback.json) · [hosted-hot-path.json](../../../reports/worker-p0/hosted-hot-path.json) · [hosted-hot-path.pprof.gz](../../../reports/worker-p0/hosted-hot-path.pprof.gz) · [hot-path-readiness-attempt.json](../../../reports/worker-p0/hot-path-readiness-attempt.json) · [hot-path-readiness-attempt-2.json](../../../reports/worker-p0/hot-path-readiness-attempt-2.json) · [hot-path-tail-attempt.json](../../../reports/worker-p0/hot-path-tail-attempt.json) |
| 07.4 · browser, JS runtimes, Wasmtime | core and component benchmarks | P · `1 1 2 1 1 1 1 2` | +0 | — | Browser, JS runtime and Wasmtime examples prove loading or execution. Equivalent size, startup and throughput measurements remain open.<br>[host-boundaries.md](../../../docs/refs/wasm/design/host-boundaries.md) · [measure.md](../../../docs/refs/guides/measure.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md) |

### Flow 08

**Diagnose failures and observe production behavior.** Hosted request correlation gains a second data source in 08.4. The receipt localizes missing CPU events and verifies full correlation on retry. It supplies no guest frame for a function-level diagnosis. [Flow criteria and test](../../flows/08-diagnose-and-observe.md)

| Case and host | Artifact | Grade and vector | Points gained | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 08.1 · Node.js | valid and truncated core modules and WASI Preview 1 command | R · `3 3 3 3 3 3 3 3` | +0 | 08-, 07- | Startup-failure controls found the binary diagnosis guide. Its Node fixture distinguishes CompileError from LinkError and verifies the correction.<br>[diagnose.md](../../../docs/refs/guides/diagnose.md)<br>[diagnose example](../../../examples/diagnose/README.md)<br>[diagnose.json](receipts/diagnose.json) |
| 08.2 · local workerd | generated Rust Worker, release package and structured logs | R · `3 3 3 2 3 3 3 3` | +0 | — | Local receipts reproduce generated-entry recovery and correlate the controlled guest failure to the release. The two-build rehearsal also identifies distinct guest digests.<br>[release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md) · [rust-worker.md](../../../docs/refs/cloudflare/rust-worker.md)<br>[worker-release example](../../../examples/worker-release/README.md) · [rust-worker example](../../../examples/rust-worker/README.md) · [staging_rollback.py](../../../tools/staging_rollback.py)<br>[release.json](receipts/release.json) · [rust-worker.json](receipts/rust-worker.json) · [entry-recovery.json](receipts/entry-recovery.json) · [staging-rollback-local.json](../../../reports/worker-p0/staging-rollback-local.json) · [release.json](../../../reports/worker-p0/regressions/release.json) |
| 08.3 · WAC, Wasmtime, Node.js via jco | provider and consumer components and generated ESM | R · `3 3 3 2 3 3 3 3` | +0 | — | WAC rejects an incompatible provider, and the replacement works on both hosts. The successful composition prompt did not ask to diagnose the mismatch.<br>[component-compose.md](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[component-compose.json](receipts/component-compose.json) |
| 08.4 · hosted Workers | Wasm bundle and operational telemetry | R · `3 3 3 3 3 3 3 3` | +0 | 08+ | B’s version-filtered tail bound the failing request to its Wasm digest and guest_execution stage. A returned HTTP 200 after rollback under a new deployment ID. Broader tracing, alerts and symbolication remain open. The benchmark matched 272 request CPU events and recovered from dropped events in an excluded run. Its separate JS profile sampled only an idle frame.<br>[release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release example](../../../examples/worker-release/README.md) · [staging_rollback.py](../../../tools/staging_rollback.py) · [hosted_rollback.py](../../../tools/hosted_rollback.py) · [private_staging_probe.cjs](../../../tools/private_staging_probe.cjs)<br>[hosted-staging-rollback.json](../../../reports/worker-p0/hosted-staging-rollback.json) · [staging-provision.json](../../../reports/worker-p0/staging-provision.json) · [hosted-hot-path.json](../../../reports/worker-p0/hosted-hot-path.json) · [hosted-hot-path.pprof.gz](../../../reports/worker-p0/hosted-hot-path.pprof.gz) · [hot-path-tail-attempt.json](../../../reports/worker-p0/hot-path-tail-attempt.json) |

### Flow 09

**Secure the host–guest boundary and supply chain.** More hashes and deployed version IDs corroborate byte identity. None of the new assets checks a trusted signer or proves a resource limit. Those requirements determine the partial and guidance grades. [Flow criteria and test](../../flows/09-boundary-and-provenance.md)

| Case and host | Artifact | Grade and vector | Points gained | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 09.1 · local workerd, Node.js | raw core module, allowlist, and packaged JS/Wasm | R · `3 3 3 3 3 3 3 3` | +0 | 09+ | A third-party guest request selected pre-start import checks, bounded input and packaged-file verification. The local fixture exercises allows, denials and digest mismatches.<br>[guest-capabilities.md](../../../docs/refs/cloudflare/guest-capabilities.md)<br>[worker-security example](../../../examples/worker-security/README.md)<br>[security.json](receipts/security.json) |
| 09.2 · Wasmtime | WASI Preview 1 command and store resource policies | G · `2 1 2 2 1 2 2 2` | +0 | — | The Preview 1 command runs with zero preopens. Store limits, fuel and denied file access still require boundary tests.<br>[host-boundaries.md](../../../docs/refs/wasm/design/host-boundaries.md) · [wasmtime-preview1.md](../../../docs/refs/wasm/wasmtime-preview1.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[wasmtime-preview1.json](receipts/wasmtime-preview1.json) |
| 09.3 · Chromium | served core module with shared memory | P · `2 2 2 2 2 2 1 2` | +0 | — | Browser isolation and shared-memory fallback ran locally. A threaded guest resource policy remains partial.<br>[browser-bun.md](../../../docs/refs/wasm/browser-bun.md) · [host-boundaries.md](../../../docs/refs/wasm/design/host-boundaries.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md)<br>[browser.json](receipts/browser.json) |
| 09.4 · hosted Workers, cross-host build chain | packaged dependency provenance | P · `2 2 2 2 1 2 1 2` | +0 | — | The local verifier catches an altered bundle and the staging record associates package digests with the deployed versions. A trusted signer and enforced dependency provenance in the delivery path remain open. The four benchmark packages also had recorded hashes and immutable version IDs. Trusted producer identity remains unverified.<br>[guest-capabilities.md](../../../docs/refs/cloudflare/guest-capabilities.md) · [release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-security example](../../../examples/worker-security/README.md) · [worker-release example](../../../examples/worker-release/README.md)<br>[security.json](receipts/security.json) · [hosted-staging-rollback.json](../../../reports/worker-p0/hosted-staging-rollback.json) · [hosted-hot-path.json](../../../reports/worker-p0/hosted-hot-path.json) |

### Flow 10

**Deploy, operate, and roll back.** The benchmark provides a second observed restoration of the earlier Worker and D1 record. The A/B/A rehearsal supplies the release failure and B-written row evidence. A partial traffic rollout and secondary-host rollback still need distinct tests. [Flow criteria and test](../../flows/10-release-and-recover.md)

| Case and host | Artifact | Grade and vector | Points gained | Route | Finding and evidence |
| --- | --- | --- | --- | --- | --- |
| 10.1 · local workerd | packaged Rust Worker and reused local D1 directory | R · `3 3 3 3 3 3 3 3` | +0 | 10+, 06- | Distinct local Rust builds reproduced A → B → A and restored A could read B’s row after the additive migration. The legacy configuration-switch rehearsal also passed its regression check.<br>[release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release example](../../../examples/worker-release/README.md) · [staging_rollback.py](../../../tools/staging_rollback.py)<br>[release.json](receipts/release.json) · [staging-rollback-local.json](../../../reports/worker-p0/staging-rollback-local.json) · [release.json](../../../reports/worker-p0/regressions/release.json) |
| 10.2 · hosted Workers | upload bundle, deployment version, traffic and D1 | R · `3 3 3 2 3 3 3 3` | +0 | — | Three 100% deployments returned 200, controlled 500, and 200. After rollback an independent deployment query found the original A version, and direct SQL confirmed both migrations and the B writer marker. The benchmark journal independently records restoration of the original traffic assignment and the existing D1 row after profiling.<br>[release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release example](../../../examples/worker-release/README.md) · [staging_rollback.py](../../../tools/staging_rollback.py) · [hosted_rollback.py](../../../tools/hosted_rollback.py) · [private_staging_probe.cjs](../../../tools/private_staging_probe.cjs)<br>[hosted-staging-rollback.json](../../../reports/worker-p0/hosted-staging-rollback.json) · [staging-provision.json](../../../reports/worker-p0/staging-provision.json) · [hosted-hot-path.json](../../../reports/worker-p0/hosted-hot-path.json) |
| 10.3 · browser, other serverless hosts, standalone Wasm hosts | released Wasm and host-specific packaging | Gap · `0 0 0 0 0 0 0 0` | +0 | — | The secondary-host fixtures stop at execution. Releasing a version and restoring an earlier one on those hosts has no guide or rehearsal.<br>[hosts.md](../../../docs/refs/wasm/hosts.md)<br>[secondary-hosts example](../../../examples/secondary-hosts/README.md) |

## Reproduce the evidence check locally

From the installed skill root, run the verifier and inspect the sampled frames with a Go toolchain providing pprof. With the pinned Python dependencies available, run the review tests to check the lock, scoring arithmetic and route evidence.

```sh
python3 tools/hosted_hot_path.py verify reports/worker-p0/hosted-hot-path.json
go tool pprof -top reports/worker-p0/hosted-hot-path.pprof.gz
python3 -m unittest discover -s tests
```
