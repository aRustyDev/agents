# Installed Wasm engineering workflow scores

The installed skill earns **786/984 (79.9%)** across 41 workflow, host and artifact cases. The current 20-chat selection receipt matches the installed entry’s SHA-256. All ten positive requests and all ten nearby controls found their expected route. [Fresh-chat results](d1-routing-selection.md) · [Criteria](../../CRITERIA.md) · [Results lock](../../.results.lock.json)

The older installation earned 530/984 and the updated workspace earned 771/984 before fresh-chat evidence. Of the 132 fingerprinted workspace inputs, 131 matched the current installation byte for byte. The revised SKILL.md adds the D1 restart and rollback triggers. The local runtime corpus contains 19 JSON receipts and one CPU profile, all verified by hash and reused here. [Prior scores](REVIEW.md) · [Installed input hashes](installed-rescore-inputs.json) · [Receipts](receipts/)

Discoverability rises from 78 to 93 out of 123 across 15 cases. A lane gets 3 when a fresh chat selected its applicable route and the paired control reached its own route. A control can also demonstrate a distinct assessed task. The lane table names each credited observation. For example, Flow 08’s deployed incident reaches hosted log guidance, while its execution evidence remains guidance-level. Host-neutral core errors use the selected diagnostic guide’s Node fixture. The other seven rubric scores carry forward from the matching asset review.

## Workflow scores

Points sum eight criteria scored 0–3 per case. R means recorded execution, G actionable guidance, P partial evidence, and Gap an uncovered outcome. The Wasmtime and Node Preview 1 cases are scored separately.

| Workflow | Prior workspace | Installed | Change | R / G / P / Gap | Cases with discovery 3 |
| --- | --- | --- | --- | --- | --- |
| [01 · Decide whether to use Wasm and choose a toolchain](#flow-01) | 52/72 | 53/72 | +1 | 1 / 2 / 0 / 0 | 1/3 |
| [02 · Compile, link, package, and reproduce a build](#flow-02) | 86/96 | 87/96 | +1 | 4 / 0 / 0 / 0 | 1/4 |
| [03 · Inspect and transform artifacts](#flow-03) | 77/96 | 78/96 | +1 | 3 / 0 / 1 / 0 | 1/4 |
| [04 · Design interfaces and compose modules or components](#flow-04) | 61/72 | 63/72 | +2 | 2 / 1 / 0 / 0 | 2/3 |
| [05 · Integrate with a host and manage execution](#flow-05) | 165/192 | 168/192 | +3 | 7 / 1 / 0 / 0 | 3/8 |
| [06 · Test correctness, compatibility, and upgrades](#flow-06) | 78/96 | 79/96 | +1 | 2 / 1 / 1 / 0 | 1/4 |
| [07 · Measure and optimize size and performance](#flow-07) | 65/96 | 67/96 | +2 | 2 / 1 / 1 / 0 | 2/4 |
| [08 · Diagnose failures and observe production behavior](#flow-08) | 83/96 | 85/96 | +2 | 3 / 1 / 0 / 0 | 2/4 |
| [09 · Secure the host–guest boundary and supply chain](#flow-09) | 66/96 | 67/96 | +1 | 1 / 1 / 2 / 0 | 1/4 |
| [10 · Deploy, operate, and roll back](#flow-10) | 38/72 | 39/72 | +1 | 1 / 1 / 0 / 1 | 1/3 |
| **All workflows** | 771/984 | 786/984 | +15 | 26 / 9 / 5 / 1 | 15/41 |

## Host and artifact matrices

The host matrix counts a multi-host case in each named context. WAC identifies the composition tool and the build-chain row identifies delivery context. Generic host groups keep their original scope. Each case belongs to one artifact family, so the artifact matrix sums to 41.

| Host or build context | Cases | Points | R / G / P / Gap | Cases with discovery 3 |
| --- | --- | --- | --- | --- |
| Bun | 3 | 63/72 | 3 / 0 / 0 / 0 | 0 |
| Chromium | 3 | 59/72 | 2 / 0 / 1 / 0 | 0 |
| Cloudflare Workers | 2 | 34/48 | 0 / 1 / 1 / 0 | 0 |
| Deno | 1 | 19/24 | 1 / 0 / 0 / 0 | 0 |
| JS runtimes | 3 | 38/72 | 0 / 2 / 1 / 0 | 0 |
| Node.js | 5 | 114/120 | 5 / 0 / 0 / 0 | 3 |
| Node.js via jco | 6 | 140/144 | 6 / 0 / 0 / 0 | 2 |
| WAC (build tool) | 1 | 23/24 | 1 / 0 / 0 / 0 | 0 |
| Wasmtime | 9 | 183/216 | 7 / 1 / 1 / 0 | 3 |
| browser | 4 | 38/96 | 0 / 2 / 1 / 1 | 0 |
| Cross-host build chain (delivery) | 1 | 14/24 | 0 / 0 / 1 / 0 | 0 |
| hosted Workers | 6 | 90/144 | 0 / 5 / 1 / 0 | 1 |
| local workerd | 13 | 296/312 | 13 / 0 / 0 / 0 | 9 |
| multiple hosts | 1 | 10/24 | 0 / 0 / 1 / 0 | 0 |
| other serverless hosts | 1 | 0/24 | 0 / 0 / 0 / 1 | 0 |
| standalone Wasm hosts | 2 | 13/48 | 0 / 1 / 0 / 1 | 0 |

| Artifact family | Cases | Points | R / G / P / Gap | Cases with discovery 3 |
| --- | --- | --- | --- | --- |
| Component and bindings | 5 | 117/120 | 5 / 0 / 0 / 0 | 2 |
| Core and JS glue | 7 | 134/168 | 4 / 2 / 1 / 0 | 1 |
| Core binary transformation | 2 | 31/48 | 1 / 0 / 1 / 0 | 0 |
| Guest and package policy | 4 | 67/96 | 1 / 1 / 2 / 0 | 1 |
| Inspection inputs | 2 | 48/48 | 2 / 0 / 0 / 0 | 2 |
| JS bundle and Wasm sidecar | 1 | 19/24 | 1 / 0 / 0 / 0 | 0 |
| Multi-host smoke suite | 1 | 23/24 | 1 / 0 / 0 / 0 | 0 |
| Other release package | 1 | 0/24 | 0 / 0 / 0 / 1 | 0 |
| Performance measurements | 5 | 90/120 | 3 / 1 / 1 / 0 | 3 |
| Target or host decision | 1 | 13/24 | 0 / 1 / 0 / 0 | 0 |
| WASI command | 2 | 42/48 | 2 / 0 / 0 / 0 | 1 |
| Worker and D1 | 2 | 48/48 | 2 / 0 / 0 / 0 | 2 |
| Worker deployment and telemetry | 4 | 68/96 | 1 / 3 / 0 / 0 | 1 |
| Worker package | 4 | 86/96 | 3 / 1 / 0 / 0 | 2 |

## Prioritized gaps

Ordered by the skill’s Workers-first scope, the consequence of getting a decision wrong, and the nearest check that could close the gap. Each item gives an observable acceptance condition. Hosted checks here are proposed staging work.

**1. P0 · Hosted Workers release, recovery and incident correlation** (05.7, 06.4, 08.4, 10.2). One failure can affect live traffic and persistent D1 data. The existing rehearsal switches local configurations over a shared Wasm binary. In an authorized staging Worker, deploy two distinct guest builds. Record version IDs, digests, traffic and binding settings. Write a D1 record with B, correlate its test failure to a request and release, restore A, then read B’s record. Exercise a backwards-compatible schema change and document the recovery checkpoint for an incompatible one.

**2. P0 · Go and TinyGo compiler, glue and Wrangler upgrades** (01.2, 02.1, 05.1, 06.3). These are primary Workers targets. The Rust compatibility matrix already demonstrates the pattern. Run baseline and candidate builds for each compiler with its own glue. Compare import/export inventories and packaged bytes, check repeated requests, and require a deliberate mismatch to fail at the expected phase.

**3. P1 · Hosted performance and cross-language adoption decisions** (01.1, 01.2, 07.2, 07.3). The local port decision is reproducible. It does not establish the deployed CPU or request-latency cost. Profile the same JS, Rust, Go and TinyGo workload on an authorized staging Worker. Check equal outputs and report package size, startup, warm latency and throughput against a budget fixed before measurement.

**4. P1 · Artifact provenance and enforced guest capabilities** (09.1, 09.2, 09.4). Local hash checks cover accidental or detectable changes. Trust in build identity and host-enforced resource limits needs separate evidence. Verify a signed release manifest against a pinned identity and reject an altered artifact or unexpected signer. In a separate Wasmtime fixture, record the denied read without a preopen and the stop condition at a configured fuel or memory limit.

**5. P1 · Secondary host upgrades, JS ownership and component interface evolution** (01.3, 04.2, 04.3, 05.6, 06.2). Existing secondary examples are pinned smoke tests with a scalar component contract. Run a baseline and candidate on matching browser/Bun/Wasmtime/jco fixtures. Add a string or list and an owned or borrowed resource, validate cleanup and reject an incompatible interface version in the native and JS hosts.

**6. P2 · Browser threading and non-Workers performance** (05.3, 07.4, 09.3). Isolation and shared-memory availability already have receipts. Scheduling, bounded concurrency and workload costs remain open. Exercise a real browser Worker running Wasm with shared memory, verify deterministic work and fallback, then capture comparable correctness, size, startup and throughput data for explicitly named host and engine versions.

**7. P2 · Verified binary rewrites and symbol-aware diagnosis** (03.2, 03.4, 08.1, 08.2). Binary inspection and an optimizer comparison exist. Custom rewrites and source-level diagnosis have a narrower audience here. Apply one controlled WAT rewrite, compare imports and exports, validate both outputs, run a behavior oracle, and demonstrate the debug-name or source-map policy on a known fixture failure.

**8. P2 · Release and restore on a secondary host** (10.3). This is the only complete coverage gap. Workers are the primary deployment target. Start with one named host, such as a browser serving versioned JS and Wasm. Publish A and B to a local test origin, switch back to A, and verify both the restored pair and recovery from a cached mismatched pair.

**9. P2 · Broader storage, runtime and build coverage** (01.3, 02.1, 02.2, 05.1, 05.5b). The tested hosts, bindings and build platform bound the portability claims. Extend one target at a time. For a new Worker binding, test a failed write and reopen. For WASI Preview 2, pin a world and invoke it with declared imports. For cross-machine builds, compare two clean packages and document any normalized differences.

## Case scores and evidence

Vectors follow the rubric order of tooling, contracts, reachability, discoverability, examples, runbooks, recovery and provenance. A dash in the route column means the 20-chat suite did not establish full discovery credit for that case. Each prompt label identifies a member of a successful pair in the [selection receipt](d1-routing-selection.json). Evidence links lead to guidance, examples and reused runtime observations.

### Flow 01

Decide whether to use Wasm and choose a toolchain.

| Case and host | Artifact | Grade / vector | Fresh route | Finding and evidence |
| --- | --- | --- | --- | --- |
| 01.1 · local workerd | TypeScript baseline and Rust wasm32 core plus TypeScript | R · `3 3 3 3 3 3 2 3` | 01 positive | The UTF-8 port decision uses a sampled CPU profile, two payload sizes and explicit end-to-end latency budgets.<br>[hot-path-port](../../../docs/refs/cloudflare/hot-path-port.md)<br>[worker-hot-path](../../../examples/worker-hot-path/README.md)<br>[hot-path](receipts/hot-path.json) |
| 01.2 · Cloudflare Workers | Go/TinyGo core and JS glue; generated Rust Worker | G · `2 2 3 2 2 2 2 2` | — | All four Workers builds ran. A same-workload comparison among languages and lifecycle choices remains open.<br>[go-worker](../../../docs/refs/cloudflare/go-worker.md) · [tinygo-worker](../../../docs/refs/cloudflare/tinygo-worker.md) · [rust-module-worker](../../../docs/refs/cloudflare/rust-module-worker.md) · [rust-worker](../../../docs/refs/cloudflare/rust-worker.md)<br>[go](../../../examples/go/README.md) · [tinygo](../../../examples/tinygo/README.md) · [rust-module](../../../examples/rust-module/README.md) · [rust-worker](../../../examples/rust-worker/README.md)<br>[go](receipts/go.json) · [tinygo](receipts/tinygo.json) · [rust-module](receipts/rust-module.json) · [rust-worker](receipts/rust-worker.json) |
| 01.3 · browser, JS runtimes, standalone Wasm hosts | core, WASI, or component target selection | G · `2 1 2 2 1 2 1 2` | — | Host and compiler selection tables give decision checks. The Node/Deno fixture covers one import-free core.<br>[hosts](../../../docs/refs/wasm/hosts.md) · [toolchains](../../../docs/refs/wasm/toolchains.md)<br>[js-host-probes](../../../docs/refs/wasm/refined/js-host-probes.md)<br>[js-host-probes](receipts/js-host-probes.json) |

### Flow 02

Compile, link, package, and reproduce a build.

| Case and host | Artifact | Grade / vector | Fresh route | Finding and evidence |
| --- | --- | --- | --- | --- |
| 02.1 · local workerd | Go and TinyGo core modules and TypeScript glue | R · `2 3 3 2 3 3 2 3` | — | Go and TinyGo each built with matching glue and served three requests. Their build routes were outside this prompt set.<br>[go-worker](../../../docs/refs/cloudflare/go-worker.md) · [tinygo-worker](../../../docs/refs/cloudflare/tinygo-worker.md)<br>[go](../../../examples/go/README.md) · [tinygo](../../../examples/tinygo/README.md)<br>[go](receipts/go.json) · [tinygo](receipts/tinygo.json) |
| 02.2 · local workerd | Rust library and TypeScript; generated Rust Worker | R · `3 3 3 3 3 3 3 3` | 02 positive, 02 nearby | Both sides of the pair distinguish Rust library glue from a generated Rust fetch entry. The clean-build matrix compares both packages.<br>[compatibility-upgrades](../../../docs/refs/cloudflare/compatibility-upgrades.md) · [rust-module-worker](../../../docs/refs/cloudflare/rust-module-worker.md) · [rust-worker](../../../docs/refs/cloudflare/rust-worker.md)<br>[worker-compat](../../../examples/worker-compat/README.md)<br>[worker-compat](receipts/worker-compat.json) |
| 02.3 · Bun | emitted JavaScript and hashed Wasm asset | R · `2 3 3 2 3 2 1 3` | — | Bun ran the source import and emitted bundle, and the sidecar bytes matched the input.<br>[browser-bun](../../../docs/refs/wasm/browser-bun.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[bun](receipts/bun.json) |
| 02.4 · Wasmtime, Node.js via jco | WAT/WIT sources, component binary, ESM and core modules | R · `3 3 3 2 3 3 3 3` | — | The component fixture builds native and jco artifacts. The composition prompt covered wiring and invoking the export, rather than reproducing the full packaging process.<br>[component-compose](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[component-compose](receipts/component-compose.json) |

### Flow 03

Inspect and transform artifacts.

| Case and host | Artifact | Grade / vector | Fresh route | Finding and evidence |
| --- | --- | --- | --- | --- |
| 03.1 · Node.js | valid core, malformed core, WASI Preview 1 command | R · `3 3 3 3 3 3 3 3` | 03 positive | The core-inspection request found the diagnostic guide whose Node fixture distinguishes malformed bytes from a missing callable and records the validation offset.<br>[diagnose](../../../docs/refs/guides/diagnose.md)<br>[diagnose](../../../examples/diagnose/README.md)<br>[diagnose](receipts/diagnose.json) |
| 03.2 · local workerd | raw and Binaryen-transformed core module | R · `2 3 3 2 3 3 2 3` | — | The optimizer fixture compares contract inventories and checks responses. Cost measurement alone leaves the transform verification route untested.<br>[hot-path-port](../../../docs/refs/cloudflare/hot-path-port.md) · [measure](../../../docs/refs/guides/measure.md)<br>[worker-hot-path](../../../examples/worker-hot-path/README.md)<br>[hot-path](receipts/hot-path.json) |
| 03.3 · Wasmtime, Node.js via jco | component binary and emitted core modules | R · `3 3 3 2 3 3 3 3` | — | The fixture checks the composed world and jco sidecar kinds. No prompt asks to inspect both representations.<br>[component-compose](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[component-compose](receipts/component-compose.json) |
| 03.4 · multiple hosts | arbitrary hand-edited Wasm binary | P · `1 1 2 1 1 1 1 2` | — | Binary structure and validation are documented. A hand-edited rewrite with behavioral and metadata checks is missing.<br>[diagnose](../../../docs/refs/guides/diagnose.md)<br>[diagnose](../../../examples/diagnose/README.md)<br>[diagnose](receipts/diagnose.json) |

### Flow 04

Design interfaces and compose modules or components.

| Case and host | Artifact | Grade / vector | Fresh route | Finding and evidence |
| --- | --- | --- | --- | --- |
| 04.1 · local workerd | Rust core and TypeScript ABI | R · `3 3 3 3 3 3 3 3` | 04 positive | The local ABI fixture exercises UTF-8 transfers, a stale view after memory growth, cleanup on error and overlapping requests.<br>[worker-abi](../../../docs/refs/cloudflare/worker-abi.md)<br>[worker-abi](../../../examples/worker-abi/README.md)<br>[worker-abi](receipts/worker-abi.json) |
| 04.2 · Wasmtime, Node.js via jco | native component and ESM with core modules | R · `3 3 3 3 3 3 3 3` | 04 nearby | The component side of the ABI/composition pair identifies WAC wiring and invocation in Wasmtime or Node. The fixture also rejects the wrong provider signature.<br>[component-compose](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[component-compose](receipts/component-compose.json) |
| 04.3 · browser, JS runtimes | core module and JS glue | G · `2 1 2 2 2 2 2 2` | — | Scalar imports and a view-growth probe cover part of this case. The generic ownership control gives no browser-specific ownership evidence.<br>[abi-memory](../../../docs/refs/wasm/design/abi-memory.md) · [hosts](../../../docs/refs/wasm/hosts.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md) · [js-host-probes](../../../docs/refs/wasm/refined/js-host-probes.md)<br>[browser](receipts/browser.json) · [bun](receipts/bun.json) · [js-host-probes](receipts/js-host-probes.json) |

### Flow 05

Integrate with a host and manage execution.

| Case and host | Artifact | Grade / vector | Fresh route | Finding and evidence |
| --- | --- | --- | --- | --- |
| 05.1 · local workerd | Go/TinyGo and Rust core with JS/TS; generated Rust Worker | R · `2 3 3 2 3 3 2 3` | — | All four local Workers returned HTTP 200 and 42. The combined host-integration case includes Go and TinyGo lifecycle handling.<br>[go-worker](../../../docs/refs/cloudflare/go-worker.md) · [tinygo-worker](../../../docs/refs/cloudflare/tinygo-worker.md) · [rust-module-worker](../../../docs/refs/cloudflare/rust-module-worker.md) · [rust-worker](../../../docs/refs/cloudflare/rust-worker.md)<br>[go](../../../examples/go/README.md) · [tinygo](../../../examples/tinygo/README.md) · [rust-module](../../../examples/rust-module/README.md) · [rust-worker](../../../examples/rust-worker/README.md)<br>[go](receipts/go.json) · [tinygo](receipts/tinygo.json) · [rust-module](receipts/rust-module.json) · [rust-worker](receipts/rust-worker.json) |
| 05.2 · local workerd | generated Rust Worker and local D1 binding | R · `3 3 3 3 3 3 3 3` | 05 positive, 10 nearby | Both D1 restart requests found the local persistence fixture. Stored records survived a restart with the same state directory.<br>[rust-worker-d1](../../../docs/refs/cloudflare/rust-worker-d1.md)<br>[rust-worker-d1](../../../examples/rust-worker-d1/README.md)<br>[rust-worker-d1](receipts/rust-worker-d1.json) |
| 05.3 · Chromium, Bun | import-bearing core module and JS, with browser shared variant or bundled Bun asset | R · `2 3 3 2 3 3 2 3` | — | Chromium ran isolated and fallback streaming paths. Bun ran the source and packaged sidecar. Neither route was prompted.<br>[browser-bun](../../../docs/refs/wasm/browser-bun.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[browser](receipts/browser.json) · [bun](receipts/bun.json) |
| 05.4 · Node.js, Deno | import-free core module and JS/TS loader | R · `2 3 3 2 2 2 2 3` | — | Node loaded the core through two import paths. Deno type-checked and ran it. The core has no host imports.<br>[hosts](../../../docs/refs/wasm/hosts.md)<br>[js-host-probes](../../../docs/refs/wasm/refined/js-host-probes.md)<br>[js-host-probes](receipts/js-host-probes.json) |
| 05.5a · Node.js | WASI Preview 1 core command | R · `3 3 3 2 3 3 3 3` | — | Node linked the Preview 1 import and started the command. The standalone control explicitly named Wasmtime.<br>[diagnose](../../../docs/refs/guides/diagnose.md) · [hosts](../../../docs/refs/wasm/hosts.md)<br>[diagnose](../../../examples/diagnose/README.md)<br>[diagnose](receipts/diagnose.json) |
| 05.5b · Wasmtime | WASI Preview 1 core command | R · `2 3 3 3 2 2 1 3` | 05 nearby | The standalone control selected the Wasmtime command guide. Its recorded command exits zero with no preopens.<br>[wasmtime-preview1](../../../docs/refs/wasm/wasmtime-preview1.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[wasmtime-preview1](receipts/wasmtime-preview1.json) |
| 05.6 · Wasmtime, Node.js via jco | native component and ESM with core modules | R · `3 3 3 3 3 3 3 3` | 04 nearby | The component prompt asks to verify the resulting export and the answer identifies both native and JavaScript invocation. The receipt checks the same result through both entry points.<br>[component-compose](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[component-compose](receipts/component-compose.json) |
| 05.7 · hosted Workers | Worker upload bundle and runtime settings | G · `2 2 3 2 2 2 2 2` | — | Hosted Worker configuration and smoke checks have a runbook. The HTTP receipts exercise local workerd.<br>[release-and-observe](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release](../../../examples/worker-release/README.md) |

### Flow 06

Test correctness, compatibility, and upgrades.

| Case and host | Artifact | Grade / vector | Fresh route | Finding and evidence |
| --- | --- | --- | --- | --- |
| 06.1 · local workerd | Rust module with JS glue and generated Rust Worker | R · `3 3 3 3 3 3 3 3` | 06 positive | Two Wrangler releases and a registry toggle exercise both Rust fixtures. The deliberate mismatch returns 422.<br>[compatibility-upgrades](../../../docs/refs/cloudflare/compatibility-upgrades.md)<br>[worker-compat](../../../examples/worker-compat/README.md)<br>[worker-compat](receipts/worker-compat.json) |
| 06.2 · Chromium, Bun, Wasmtime, Node.js via jco | core modules, Preview 1 command, component and transpiled ESM | R · `3 3 3 2 3 3 3 3` | — | The secondary smoke checks cover their recorded runtime versions. An upgrade verdict needs a baseline and candidate on the same fixtures.<br>[browser-bun](../../../docs/refs/wasm/browser-bun.md) · [wasmtime-preview1](../../../docs/refs/wasm/wasmtime-preview1.md) · [component-compose](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[browser](receipts/browser.json) · [bun](receipts/bun.json) · [wasmtime-preview1](receipts/wasmtime-preview1.json) · [component-compose](receipts/component-compose.json) |
| 06.3 · Cloudflare Workers | Go/TinyGo core and matching glue | P · `2 2 3 2 2 2 2 2` | — | Go and TinyGo each run with matching glue. A compiler/glue/Wrangler upgrade comparison is missing.<br>[go-worker](../../../docs/refs/cloudflare/go-worker.md) · [tinygo-worker](../../../docs/refs/cloudflare/tinygo-worker.md)<br>[go](../../../examples/go/README.md) · [tinygo](../../../examples/tinygo/README.md)<br>[go](receipts/go.json) · [tinygo](receipts/tinygo.json) |
| 06.4 · hosted Workers | staged Worker version and runtime settings | G · `2 2 2 2 1 2 2 2` | — | The runbook describes staged verification. A hosted compatibility-date or runtime-setting change has no recorded before-and-after results.<br>[release-and-observe](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release](../../../examples/worker-release/README.md) |

### Flow 07

Measure and optimize size and performance.

| Case and host | Artifact | Grade / vector | Fresh route | Finding and evidence |
| --- | --- | --- | --- | --- |
| 07.1 · local workerd | JS baseline, raw core, Binaryen core, and upload bundles | R · `2 3 3 3 3 3 1 3` | 07 positive, 03 nearby | The measurement prompt and optimizer control found the raw/optimized/JS comparison. The complete bundle grew even though the core shrank.<br>[measure](../../../docs/refs/guides/measure.md)<br>[benchmark](../../../examples/benchmark/README.md)<br>[benchmark](receipts/benchmark.json) |
| 07.2 · local workerd | JS CPU profile and Rust core with TS | R · `2 3 3 3 3 3 2 3` | 01 positive | The port decision explicitly called for a Worker latency budget. The selected profile-and-port workflow measures the complete request and records the decision.<br>[hot-path-port](../../../docs/refs/cloudflare/hot-path-port.md)<br>[worker-hot-path](../../../examples/worker-hot-path/README.md)<br>[hot-path](receipts/hot-path.json) |
| 07.3 · hosted Workers | upload bundle and production profiles | G · `2 1 2 2 1 2 2 2` | — | The guides identify hosted timing constraints and profiling steps. No hosted profile or latency distribution is recorded.<br>[hot-path-port](../../../docs/refs/cloudflare/hot-path-port.md) · [release-and-observe](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-hot-path](../../../examples/worker-hot-path/README.md) |
| 07.4 · browser, JS runtimes, Wasmtime | core and component benchmarks | P · `1 1 2 1 1 1 1 2` | — | Browser, JS runtime and Wasmtime examples prove loading or execution. Equivalent size, startup and throughput measurements remain open.<br>[host-boundaries](../../../docs/refs/wasm/design/host-boundaries.md) · [measure](../../../docs/refs/guides/measure.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md) |

### Flow 08

Diagnose failures and observe production behavior.

| Case and host | Artifact | Grade / vector | Fresh route | Finding and evidence |
| --- | --- | --- | --- | --- |
| 08.1 · Node.js | valid and truncated core modules and WASI Preview 1 command | R · `3 3 3 3 3 3 3 3` | 08 nearby, 07 nearby | Startup-failure controls found the binary diagnosis guide. Its Node fixture distinguishes CompileError from LinkError and verifies the correction.<br>[diagnose](../../../docs/refs/guides/diagnose.md)<br>[diagnose](../../../examples/diagnose/README.md)<br>[diagnose](receipts/diagnose.json) |
| 08.2 · local workerd | generated Rust Worker, release package and structured logs | R · `3 3 3 2 3 3 3 3` | — | The local missing-entry recovery and release-correlated error are recorded. The incident positive asked about a deployed Worker.<br>[release-and-observe](../../../docs/refs/cloudflare/release-and-observe.md) · [rust-worker](../../../docs/refs/cloudflare/rust-worker.md)<br>[worker-release](../../../examples/worker-release/README.md) · [rust-worker](../../../examples/rust-worker/README.md)<br>[release](receipts/release.json) · [rust-worker](receipts/rust-worker.json) · [entry-recovery](receipts/entry-recovery.json) |
| 08.3 · WAC, Wasmtime, Node.js via jco | provider and consumer components and generated ESM | R · `3 3 3 2 3 3 3 3` | — | WAC rejects an incompatible provider, and the replacement works on both hosts. The successful composition prompt did not ask to diagnose the mismatch.<br>[component-compose](../../../docs/refs/wasm/component-compose.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[component-compose](receipts/component-compose.json) |
| 08.4 · hosted Workers | Wasm bundle and operational telemetry | G · `2 1 2 3 1 2 2 2` | 08 positive | The deployed-incident request found hosted log and version correlation guidance. The only captured correlated log came from a local rehearsal.<br>[release-and-observe](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release](../../../examples/worker-release/README.md) |

### Flow 09

Secure the host–guest boundary and supply chain.

| Case and host | Artifact | Grade / vector | Fresh route | Finding and evidence |
| --- | --- | --- | --- | --- |
| 09.1 · local workerd, Node.js | raw core module, allowlist, and packaged JS/Wasm | R · `3 3 3 3 3 3 3 3` | 09 positive | A third-party guest request selected pre-start import checks, bounded input and packaged-file verification. The local fixture exercises allows, denials and digest mismatches.<br>[guest-capabilities](../../../docs/refs/cloudflare/guest-capabilities.md)<br>[worker-security](../../../examples/worker-security/README.md)<br>[security](receipts/security.json) |
| 09.2 · Wasmtime | WASI Preview 1 command and store resource policies | G · `2 1 2 2 1 2 2 2` | — | The Preview 1 command runs with zero preopens. Store limits, fuel and denied file access still require boundary tests.<br>[host-boundaries](../../../docs/refs/wasm/design/host-boundaries.md) · [wasmtime-preview1](../../../docs/refs/wasm/wasmtime-preview1.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[wasmtime-preview1](receipts/wasmtime-preview1.json) |
| 09.3 · Chromium | served core module with shared memory | P · `2 2 2 2 2 2 1 2` | — | Browser isolation and shared-memory fallback ran locally. A threaded guest resource policy remains partial.<br>[browser-bun](../../../docs/refs/wasm/browser-bun.md) · [host-boundaries](../../../docs/refs/wasm/design/host-boundaries.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md)<br>[browser](receipts/browser.json) |
| 09.4 · hosted Workers, cross-host build chain | packaged dependency provenance | P · `2 2 2 2 1 2 1 2` | — | Local digests catch changes to the loader and guest. Signed build identity and verification in the delivery path remain open.<br>[guest-capabilities](../../../docs/refs/cloudflare/guest-capabilities.md)<br>[worker-security](../../../examples/worker-security/README.md)<br>[security](receipts/security.json) |

### Flow 10

Deploy, operate, and roll back.

| Case and host | Artifact | Grade / vector | Fresh route | Finding and evidence |
| --- | --- | --- | --- | --- |
| 10.1 · local workerd | packaged Rust Worker and reused local D1 directory | R · `3 3 3 3 3 3 3 3` | 10 positive, 06 nearby | Both rollback rehearsals found the release guide. Restoring A leaves B's D1 record readable under local workerd.<br>[release-and-observe](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release](../../../examples/worker-release/README.md)<br>[release](receipts/release.json) |
| 10.2 · hosted Workers | upload bundle, deployment version, traffic and D1 | G · `2 2 2 2 1 2 2 2` | — | Hosted traffic, active version and binding or migration checks are documented. A real staged restoration with retained D1 data needs its own receipt.<br>[release-and-observe](../../../docs/refs/cloudflare/release-and-observe.md)<br>[worker-release](../../../examples/worker-release/README.md) |
| 10.3 · browser, other serverless hosts, standalone Wasm hosts | released Wasm and host-specific packaging | Gap · `0 0 0 0 0 0 0 0` | — | The secondary-host fixtures stop at execution. Releasing a version and restoring an earlier one on those hosts has no guide or rehearsal.<br>[hosts](../../../docs/refs/wasm/hosts.md)<br>[secondary-hosts](../../../examples/secondary-hosts/README.md) |
