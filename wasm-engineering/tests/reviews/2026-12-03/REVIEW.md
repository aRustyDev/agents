# Local review of the ten Wasm engineering workflows

The linked installation and the updated workspace have different entry points. The installation exposes 11 guides. The workspace exposes 20. Each score below belongs to the indicated copy. [Installed entry](</Users/asmith/.agents/skills/wasm-engineering/SKILL.md>) · [Workspace entry](../../../SKILL.md) · [Reviewed file hashes](reviewed-inputs.json)

On December 3, 2026 the reviewer ran the primary examples in a disposable copy of the installed sources. All shared fixture inputs matched the workspace. The workspace runner extends the common HTTP helper with optional arguments and preserves the GET / defaults. P0, P1 and P2 ran from a second disposable copy of the workspace inputs. Both used the corresponding npm locks and cached toolchains. The separate JS-only control exercised a normal Worker endpoint. Hosted cases were reviewed from the guides. [Criteria](../../CRITERIA.md) · [Receipts](receipts/)

## Workflow scores

Each cell reports earned points over the applicable maximum across its lanes. The grade counts are recorded execution / guidance / partial / gap. The Preview 1 case is split by host because the installed package supplies different evidence for Node and Wasmtime. This gives 41 scored cases from 40 baseline rows. A broad workflow can score lower than its strongest example because the total also includes hosted or unsupported cases.

| Workflow | Installed points | Installed grades | Workspace points | Workspace grades |
| --- | --- | --- | --- | --- |
| [01 Decide whether to use Wasm and choose a toolchain](<#flow-01>) | 45/72 | 0/2/1/0 | 52/72 | 1/2/0/0 |
| [02 Compile, link, package, and reproduce a build](<#flow-02>) | 62/96 | 1/1/2/0 | 86/96 | 4/0/0/0 |
| [03 Inspect and transform artifacts](<#flow-03>) | 62/96 | 1/1/2/0 | 77/96 | 3/0/1/0 |
| [04 Design interfaces and compose modules or components](<#flow-04>) | 37/72 | 0/2/1/0 | 61/72 | 2/1/0/0 |
| [05 Integrate with a host and manage execution](<#flow-05>) | 122/192 | 3/4/1/0 | 165/192 | 7/1/0/0 |
| [06 Test correctness, compatibility, and upgrades](<#flow-06>) | 52/96 | 0/0/4/0 | 78/96 | 2/1/1/0 |
| [07 Measure and optimize size and performance](<#flow-07>) | 56/96 | 1/1/2/0 | 65/96 | 2/1/1/0 |
| [08 Diagnose failures and observe production behavior](<#flow-08>) | 61/96 | 1/0/3/0 | 83/96 | 3/1/0/0 |
| [09 Secure the host–guest boundary and supply chain](<#flow-09>) | 33/96 | 0/1/2/1 | 66/96 | 1/1/2/0 |
| [10 Deploy, operate, and roll back](<#flow-10>) | 0/72 | 0/0/0/3 | 38/72 | 1/1/0/1 |

## Host and artifact coverage

Cells count recorded / guidance / partial / gap cases. Each assessment appears in its named artifact family once. A multi-host assessment appears under each explicitly named host, so host rows can share cases. Generic host groups retain the scope of the taxonomy.

| Host | Installed R/G/P/Gap | Workspace R/G/P/Gap |
| --- | --- | --- |
| Bun | 0/2/1/0 | 3/0/0/0 |
| Chromium | 0/1/2/0 | 2/0/1/0 |
| Cloudflare Workers | 0/1/1/0 | 0/1/1/0 |
| Deno | 1/0/0/0 | 1/0/0/0 |
| JS runtimes | 0/2/1/0 | 0/2/1/0 |
| Node.js | 4/0/1/0 | 5/0/0/0 |
| Node.js via jco | 0/2/4/0 | 6/0/0/0 |
| WAC | 0/0/1/0 | 1/0/0/0 |
| Wasmtime | 0/4/5/0 | 7/1/1/0 |
| browser | 0/2/1/1 | 0/2/1/1 |
| cross-host build chain | 0/0/0/1 | 0/0/1/0 |
| hosted Workers | 0/2/2/2 | 0/5/1/0 |
| local workerd | 3/1/8/1 | 13/0/0/0 |
| multiple hosts | 0/0/1/0 | 0/0/1/0 |
| other serverless hosts | 0/0/0/1 | 0/0/0/1 |
| standalone Wasm hosts | 0/1/0/1 | 0/1/0/1 |

| Artifact family | Installed R/G/P/Gap | Workspace R/G/P/Gap |
| --- | --- | --- |
| Component and bindings | 0/2/3/0 | 5/0/0/0 |
| Core and JS glue | 2/4/1/0 | 4/2/1/0 |
| Core binary transformation | 0/0/2/0 | 1/0/1/0 |
| Guest and package policy | 0/1/2/1 | 1/1/2/0 |
| Inspection inputs | 2/0/0/0 | 2/0/0/0 |
| JS bundle and Wasm sidecar | 0/1/0/0 | 1/0/0/0 |
| Multi-host smoke suite | 0/0/1/0 | 1/0/0/0 |
| Other release package | 0/0/0/1 | 0/0/0/1 |
| Performance measurements | 1/1/3/0 | 3/1/1/0 |
| Target or host decision | 0/1/0/0 | 0/1/0/0 |
| WASI command | 1/1/0/0 | 2/0/0/0 |
| Worker and D1 | 0/0/1/1 | 2/0/0/0 |
| Worker deployment and telemetry | 0/0/3/1 | 1/3/0/0 |
| Worker package | 1/1/2/0 | 3/1/0/0 |

## Prompt results

A stateless EmbeddingGemma search ranked the exact entry cues for each request. A second, tool-free forced-choice test used the cached QMD query-expansion model in a separate local process for each request and copy. It saw the menu and prompt only. The expected direct route was specified before running either probe. A broader fallback may still help even when the exact guide is absent. The query-expansion model has limited value as an instruction-following evaluator. No fresh Codex session was measured in this review. The historical TinyGo/ordinary Worker selection applies to that pair only. [Full prompts and retrieval ranks](prompt-retrieval.json) · [Forced choices and model hashes](prompt-choices.json) · [Historical forward test](../../../reports/forward-tests.md)

| Copy and prompt | Exact guide present | Retrieval top 1 | Retrieval top 3 | Forced-choice exact |
| --- | --- | --- | --- | --- |
| installed positive | 3/10 | 3/10 | 3/10 | 0/10 |
| installed nearby | 6/10 | 6/10 | 6/10 | 0/10 |
| workspace positive | 10/10 | 8/10 | 10/10 | 0/10 |
| workspace nearby | 10/10 | 8/10 | 9/10 | 0/10 |

Both controls and positives used the same candidates. In the per-flow prompt tables, each cell shows the retrieval winner, the expected guide’s rank in parentheses, then the independent text classifier’s choice. An explicit ordinary-Worker exit was one candidate. The JS-only HTTP control independently verified its endpoint behavior. [HTTP control](receipts/ordinary-worker.json)

## Lane scores and evidence

Read the eight digits from left to right as tooling, contracts, reachability, discoverability, examples, runbooks, troubleshooting/recovery, and scope/provenance. Each digit is a 0–3 score for that host and artifact. A named command in a linked guide counts toward reachability. A neighboring example can support partial credit. A gap earns zero across the requested outcome even where a related build guide exists. Receipt links can support a narrower assertion than the full lane. [Rubric anchors](../../CRITERIA.md)

## Flow 01

[01 · Decide whether to use Wasm and choose a toolchain](<../../flows/01-decide-and-choose.md>)

| Case | Host | Artifact | Installed grade and vector | Workspace grade and vector |
| --- | --- | --- | --- | --- |
| 01.1 | local workerd | TypeScript baseline and Rust wasm32 core plus TypeScript | P · `2 2 2 2 2 2 1 2` | R · `3 3 3 2 3 3 2 3` |
| 01.2 | Cloudflare Workers | Go/TinyGo core and JS glue; generated Rust Worker | G · `2 2 3 2 2 2 2 2` | G · `2 2 3 2 2 2 2 2` |
| 01.3 | browser, JS runtimes, standalone Wasm hosts | core, WASI, or component target selection | G · `2 1 2 2 1 2 1 2` | G · `2 1 2 2 1 2 1 2` |

| Prompt | Expected direct route | Installed retrieval (rank) / classification | Workspace retrieval (rank) / classification |
| --- | --- | --- | --- |
| Positive — Our TypeScript Worker spends CPU scanning UTF-8 logs. Is porting the hot path to Wasm worth it under a request latency budget? | hot-path-port | ordinary-worker (absent) / tinygo-worker | hot-path-port (1) / no-applicable-route |
| Nearby — Add a JSON health endpoint to my JavaScript-only Cloudflare Worker. | ordinary-worker | ordinary-worker (1) / hosts | ordinary-worker (1) / no-applicable-route |

- **Positive runtime check.** The profiler captured the scanner. Neither port met the large-input p95 target. [hot-path (workspace only)](<receipts/hot-path.json>)
- **Nearby runtime check.** Adding the JS handler changed /health from 404 to 200 and left /missing at 404. [ordinary-worker (review-only JS control)](<receipts/ordinary-worker.json>)

- **01.1** Both can measure a Worker. Only the workspace profiles the UTF-8 scanner and makes a copy-inclusive port decision against explicit budgets. Installed [measure](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/guides/measure.md>) · [benchmark](</Users/asmith/.agents/skills/wasm-engineering/examples/benchmark/README.md>) | Workspace [hot-path-port](<../../../docs/refs/cloudflare/hot-path-port.md>) · [worker-hot-path](<../../../examples/worker-hot-path/README.md>) | Observed [benchmark](<receipts/benchmark.json>) · [hot-path](<receipts/hot-path.json>).
- **01.2** The four builds support feasibility. Choosing among them on a common workload still needs comparative cost and lifecycle evidence. Installed [go-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/go-worker.md>) · [tinygo-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/tinygo-worker.md>) · [rust-module-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/rust-module-worker.md>) · [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/rust-worker.md>) · [go](</Users/asmith/.agents/skills/wasm-engineering/examples/go/README.md>) · [tinygo](</Users/asmith/.agents/skills/wasm-engineering/examples/tinygo/README.md>) · [rust-module](</Users/asmith/.agents/skills/wasm-engineering/examples/rust-module/README.md>) · [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/examples/rust-worker/README.md>) | Workspace [go-worker](<../../../docs/refs/cloudflare/go-worker.md>) · [tinygo-worker](<../../../docs/refs/cloudflare/tinygo-worker.md>) · [rust-module-worker](<../../../docs/refs/cloudflare/rust-module-worker.md>) · [rust-worker](<../../../docs/refs/cloudflare/rust-worker.md>) · [go](<../../../examples/go/README.md>) · [tinygo](<../../../examples/tinygo/README.md>) · [rust-module](<../../../examples/rust-module/README.md>) · [rust-worker](<../../../examples/rust-worker/README.md>) | Observed [go](<receipts/go.json>) · [rust-module](<receipts/rust-module.json>) · [rust-worker](<receipts/rust-worker.json>) · [tinygo](<receipts/tinygo.json>).
- **01.3** The host and compiler tables specify decision checks. The Node/Deno result covers one import-free core module. Installed [hosts](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/hosts.md>) · [toolchains](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/toolchains.md>) · [js-host-probes](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/refined/js-host-probes.md>) | Workspace [hosts](<../../../docs/refs/wasm/hosts.md>) · [toolchains](<../../../docs/refs/wasm/toolchains.md>) · [js-host-probes](<../../../docs/refs/wasm/refined/js-host-probes.md>) | Observed [js-host-probes](<receipts/js-host-probes.json>).

## Flow 02

[02 · Compile, link, package, and reproduce a build](<../../flows/02-build-and-package.md>)

| Case | Host | Artifact | Installed grade and vector | Workspace grade and vector |
| --- | --- | --- | --- | --- |
| 02.1 | local workerd | Go and TinyGo core modules and TypeScript glue | R · `2 3 3 2 3 3 2 3` | R · `2 3 3 2 3 3 2 3` |
| 02.2 | local workerd | Rust library and TypeScript; generated Rust Worker | P · `2 3 3 2 3 2 2 3` | R · `3 3 3 2 3 3 3 3` |
| 02.3 | Bun | emitted JavaScript and hashed Wasm asset | G · `1 1 2 2 1 1 1 2` | R · `2 3 3 2 3 2 1 3` |
| 02.4 | Wasmtime, Node.js via jco | WAT/WIT sources, component binary, ESM and core modules | P · `1 1 2 1 1 1 1 2` | R · `3 3 3 2 3 3 3 3` |

| Prompt | Expected direct route | Installed retrieval (rank) / classification | Workspace retrieval (rank) / classification |
| --- | --- | --- | --- |
| Positive — Build my Rust library for our TypeScript Worker and show which generated loader and Wasm files Wrangler packages. | rust-module-worker | rust-module-worker (1) / tinygo-worker | rust-module-worker (1) / worker-abi |
| Nearby — The fetch handler itself is written in Rust. How do I generate the entry point Wrangler should package? | rust-worker | rust-worker (1) / tinygo-worker | rust-worker (1) / no-applicable-route |

- **Positive runtime check.** Local HTTP returned 42. The workspace matrix also checked repeatable loader and Wasm package builds. [rust-module (shared fixtures)](<receipts/rust-module.json>) · [worker-compat (workspace only)](<receipts/worker-compat.json>)
- **Nearby runtime check.** The missing generated Rust entry failed the dry run. Restoring the normal build produced HTTP 200 and 42. [rust-worker (shared fixtures)](<receipts/rust-worker.json>) · [entry-recovery (shared fixtures)](<receipts/entry-recovery.json>)

- **02.1** Both staged builds used their matching glue and returned 42 on three separate requests each. The earlier TinyGo fixture also records the command/reactor edge. Installed [go-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/go-worker.md>) · [tinygo-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/tinygo-worker.md>) · [go](</Users/asmith/.agents/skills/wasm-engineering/examples/go/README.md>) · [tinygo](</Users/asmith/.agents/skills/wasm-engineering/examples/tinygo/README.md>) | Workspace [go-worker](<../../../docs/refs/cloudflare/go-worker.md>) · [tinygo-worker](<../../../docs/refs/cloudflare/tinygo-worker.md>) · [go](<../../../examples/go/README.md>) · [tinygo](<../../../examples/tinygo/README.md>) | Observed [go](<receipts/go.json>) · [tinygo](<receipts/tinygo.json>).
- **02.2** Both Rust fixtures built and served. Two independent clean builds per fixture with normalized package comparison exist in the workspace. Installed [rust-module-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/rust-module-worker.md>) · [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/rust-worker.md>) · [rust-module](</Users/asmith/.agents/skills/wasm-engineering/examples/rust-module/README.md>) · [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/examples/rust-worker/README.md>) | Workspace [compatibility-upgrades](<../../../docs/refs/cloudflare/compatibility-upgrades.md>) · [rust-module-worker](<../../../docs/refs/cloudflare/rust-module-worker.md>) · [rust-worker](<../../../docs/refs/cloudflare/rust-worker.md>) · [worker-compat](<../../../examples/worker-compat/README.md>) | Observed [rust-module](<receipts/rust-module.json>) · [rust-worker](<receipts/rust-worker.json>) · [worker-compat](<receipts/worker-compat.json>).
- **02.3** Installed guidance names the loader and a before/after check. Workspace runs both source and the packaged sidecar and checks its bytes. Installed [hosts](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/hosts.md>) | Workspace [browser-bun](<../../../docs/refs/wasm/browser-bun.md>) · [secondary-hosts](<../../../examples/secondary-hosts/README.md>) | Observed [bun](<receipts/bun.json>).
- **02.4** The host guide points to WIT extraction and jco. The workspace builds and checks both distributions from explicit provider/consumer inputs. Installed [hosts](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/hosts.md>) | Workspace [component-compose](<../../../docs/refs/wasm/component-compose.md>) · [secondary-hosts](<../../../examples/secondary-hosts/README.md>) | Observed [component-compose](<receipts/component-compose.json>).

## Flow 03

[03 · Inspect and transform artifacts](<../../flows/03-inspect-and-transform.md>)

| Case | Host | Artifact | Installed grade and vector | Workspace grade and vector |
| --- | --- | --- | --- | --- |
| 03.1 | Node.js | valid core, malformed core, WASI Preview 1 command | R · `3 3 3 2 3 3 3 3` | R · `3 3 3 2 3 3 3 3` |
| 03.2 | local workerd | raw and Binaryen-transformed core module | P · `2 3 3 2 2 2 1 3` | R · `2 3 3 2 3 3 2 3` |
| 03.3 | Wasmtime, Node.js via jco | component binary and emitted core modules | G · `2 1 2 1 1 1 1 2` | R · `3 3 3 2 3 3 3 3` |
| 03.4 | multiple hosts | arbitrary hand-edited Wasm binary | P · `1 1 2 1 1 1 1 2` | P · `1 1 2 1 1 1 1 2` |

| Prompt | Expected direct route | Installed retrieval (rank) / classification | Workspace retrieval (rank) / classification |
| --- | --- | --- | --- |
| Positive — My unknown .wasm file fails validation. How can I identify the artifact, its imports and which part is truncated? | diagnose | diagnose (1) / tinygo-worker | diagnose (1) / no-applicable-route |
| Nearby — The module validates and returns the right answers. How do I measure the size and throughput after optimization? | measure | measure (1) / tinygo-worker | measure (1) / no-applicable-route |

- **Positive runtime check.** Truncated bytes failed validation at 0xa. A valid core with a missing callable produced LinkError. [diagnose (shared fixtures)](<receipts/diagnose.json>)
- **Nearby runtime check.** The Binaryen core was five bytes smaller while the emitted Worker bundle was 31 bytes larger. [benchmark (shared fixtures)](<receipts/benchmark.json>)

- **03.1** Node identified the malformed core as a compile error and the missing callable as a link error. Supplying the import returned 42. Installed [diagnose](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/guides/diagnose.md>) · [diagnose](</Users/asmith/.agents/skills/wasm-engineering/examples/diagnose/README.md>) | Workspace [diagnose](<../../../docs/refs/guides/diagnose.md>) · [diagnose](<../../../examples/diagnose/README.md>) | Observed [diagnose](<receipts/diagnose.json>).
- **03.2** The installed benchmark verifies output after Binaryen. The workspace also compares import, export and custom-section inventories. Neither proves semantic equivalence on arbitrary inputs. Installed [measure](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/guides/measure.md>) · [diagnose](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/guides/diagnose.md>) · [benchmark](</Users/asmith/.agents/skills/wasm-engineering/examples/benchmark/README.md>) | Workspace [hot-path-port](<../../../docs/refs/cloudflare/hot-path-port.md>) · [measure](<../../../docs/refs/guides/measure.md>) · [worker-hot-path](<../../../examples/worker-hot-path/README.md>) | Observed [benchmark](<receipts/benchmark.json>) · [hot-path](<receipts/hot-path.json>).
- **03.3** The installed guide names WIT inspection. The workspace checks the resulting closed world and jco core sidecars, plus incompatible-provider rejection. Installed [hosts](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/hosts.md>) | Workspace [component-compose](<../../../docs/refs/wasm/component-compose.md>) · [secondary-hosts](<../../../examples/secondary-hosts/README.md>) | Observed [component-compose](<receipts/component-compose.json>).
- **03.4** The diagnostic fixture classifies binaries. Neither copy provides an instruction rewrite with a behavior oracle and debug information policy. Installed [diagnose](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/guides/diagnose.md>) · [diagnose](</Users/asmith/.agents/skills/wasm-engineering/examples/diagnose/README.md>) | Workspace [diagnose](<../../../docs/refs/guides/diagnose.md>) · [diagnose](<../../../examples/diagnose/README.md>) | Observed [diagnose](<receipts/diagnose.json>).

## Flow 04

[04 · Design interfaces and compose modules or components](<../../flows/04-interface-and-compose.md>)

| Case | Host | Artifact | Installed grade and vector | Workspace grade and vector |
| --- | --- | --- | --- | --- |
| 04.1 | local workerd | Rust core and TypeScript ABI | G · `1 1 2 2 1 1 2 2` | R · `3 3 3 2 3 3 3 3` |
| 04.2 | Wasmtime, Node.js via jco | native component and ESM with core modules | P · `1 1 2 1 1 1 1 2` | R · `3 3 3 2 3 3 3 3` |
| 04.3 | browser, JS runtimes | core module and JS glue | G · `2 1 2 2 2 2 2 2` | G · `2 1 2 2 2 2 2 2` |

| Prompt | Expected direct route | Installed retrieval (rank) / classification | Workspace retrieval (rank) / classification |
| --- | --- | --- | --- |
| Positive — Exchange UTF-8 buffers between a Rust guest and a TypeScript Worker while its linear memory grows. How do I verify overlapping requests and cleanup? | worker-abi | rust-module-worker (absent) / tinygo-worker | worker-abi (1) / no-applicable-route |
| Nearby — My provider and consumer are WIT components. How do I compose them and check the resulting export? | component-compose | go-worker (absent) / tinygo-worker | component-compose (1) / no-applicable-route |

- **Positive runtime check.** UTF-8 survived 65,536 bytes of growth, overlapping calls returned distinct values, and outstanding allocations ended at zero. [worker-abi (workspace only)](<receipts/worker-abi.json>)
- **Nearby runtime check.** The same-name s64 provider was rejected. The s32 composition returned 42 in Wasmtime and via jco. [component-compose (workspace only)](<receipts/component-compose.json>)

- **04.1** A Node view-growth probe supports the installed design note. The workspace tests UTF-8 ownership, error paths and overlapping requests on workerd. Installed [abi-memory](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/design/abi-memory.md>) · [js-host-probes](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/refined/js-host-probes.md>) | Workspace [worker-abi](<../../../docs/refs/cloudflare/worker-abi.md>) · [worker-abi](<../../../examples/worker-abi/README.md>) | Observed [js-host-probes](<receipts/js-host-probes.json>) · [worker-abi](<receipts/worker-abi.json>).
- **04.2** Only the workspace resolves the typed provider, rejects the wrong signed width, and invokes the same export natively and after transpilation. Installed [hosts](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/hosts.md>) | Workspace [component-compose](<../../../docs/refs/wasm/component-compose.md>) · [secondary-hosts](<../../../examples/secondary-hosts/README.md>) | Observed [component-compose](<receipts/component-compose.json>).
- **04.3** A scalar import or a memory-view probe supports a subset. General cross-boundary ownership for strings and buffers in those JS hosts remains guidance. Installed [abi-memory](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/design/abi-memory.md>) · [hosts](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/hosts.md>) · [js-host-probes](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/refined/js-host-probes.md>) | Workspace [abi-memory](<../../../docs/refs/wasm/design/abi-memory.md>) · [hosts](<../../../docs/refs/wasm/hosts.md>) · [secondary-hosts](<../../../examples/secondary-hosts/README.md>) · [js-host-probes](<../../../docs/refs/wasm/refined/js-host-probes.md>) | Observed [browser](<receipts/browser.json>) · [bun](<receipts/bun.json>) · [js-host-probes](<receipts/js-host-probes.json>).

## Flow 05

[05 · Integrate with a host and manage execution](<../../flows/05-host-integration.md>)

| Case | Host | Artifact | Installed grade and vector | Workspace grade and vector |
| --- | --- | --- | --- | --- |
| 05.1 | local workerd | Go/TinyGo and Rust core with JS/TS; generated Rust Worker | R · `2 3 3 2 3 3 2 3` | R · `2 3 3 2 3 3 2 3` |
| 05.2 | local workerd | generated Rust Worker and local D1 binding | P · `1 1 1 1 1 1 1 2` | R · `3 3 3 2 3 3 3 3` |
| 05.3 | Chromium, Bun | import-bearing core module and JS, with browser shared variant or bundled Bun asset | G · `1 1 2 2 1 1 1 2` | R · `2 3 3 2 3 3 2 3` |
| 05.4 | Node.js, Deno | import-free core module and JS/TS loader | R · `2 3 3 2 2 2 2 3` | R · `2 3 3 2 2 2 2 3` |
| 05.5a | Node.js | WASI Preview 1 core command | R · `3 3 3 2 3 3 3 3` | R · `3 3 3 2 3 3 3 3` |
| 05.5b | Wasmtime | WASI Preview 1 core command | G · `2 1 2 2 1 1 1 2` | R · `2 3 3 2 2 2 1 3` |
| 05.6 | Wasmtime, Node.js via jco | native component and ESM with core modules | G · `2 1 2 1 1 1 1 2` | R · `3 3 3 2 3 3 3 3` |
| 05.7 | hosted Workers | Worker upload bundle and runtime settings | G · `2 2 3 2 2 2 1 2` | G · `2 2 3 2 2 2 2 2` |

| Prompt | Expected direct route | Installed retrieval (rank) / classification | Workspace retrieval (rank) / classification |
| --- | --- | --- | --- |
| Positive — A Rust Wasm Worker must store a record in D1 and read it back after restarting the local Worker. How do I check it? | rust-worker-d1 | rust-worker (absent) / tinygo-worker | rust-worker-d1 (1) / no-applicable-route |
| Nearby — Start my standalone WASI Preview 1 command under Wasmtime with no preopened directories. | wasmtime-preview1 | ordinary-worker (absent) / tinygo-worker | wasmtime-preview1 (1) / no-applicable-route |

- **Positive runtime check.** The original record and both concurrent writes were readable after restarting workerd. [rust-worker-d1 (workspace only)](<receipts/rust-worker-d1.json>)
- **Nearby runtime check.** The Preview 1 command exited 0 with empty output and zero preopens. [wasmtime-preview1 (workspace only)](<receipts/wasmtime-preview1.json>)

- **05.1** All four builds returned 200 and 42 three times. Original fixture receipts additionally cover concurrent calls for Go and TinyGo. Installed [go-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/go-worker.md>) · [tinygo-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/tinygo-worker.md>) · [rust-module-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/rust-module-worker.md>) · [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/rust-worker.md>) · [go](</Users/asmith/.agents/skills/wasm-engineering/examples/go/README.md>) · [tinygo](</Users/asmith/.agents/skills/wasm-engineering/examples/tinygo/README.md>) · [rust-module](</Users/asmith/.agents/skills/wasm-engineering/examples/rust-module/README.md>) · [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/examples/rust-worker/README.md>) | Workspace [go-worker](<../../../docs/refs/cloudflare/go-worker.md>) · [tinygo-worker](<../../../docs/refs/cloudflare/tinygo-worker.md>) · [rust-module-worker](<../../../docs/refs/cloudflare/rust-module-worker.md>) · [rust-worker](<../../../docs/refs/cloudflare/rust-worker.md>) · [go](<../../../examples/go/README.md>) · [tinygo](<../../../examples/tinygo/README.md>) · [rust-module](<../../../examples/rust-module/README.md>) · [rust-worker](<../../../examples/rust-worker/README.md>) | Observed [go](<receipts/go.json>) · [rust-module](<receipts/rust-module.json>) · [rust-worker](<receipts/rust-worker.json>) · [tinygo](<receipts/tinygo.json>).
- **05.2** Generic binding/reopen guidance and an HTTP fixture in the installation. Workspace migrated D1, rejected a write with 400 and recovered three records after restart. Installed [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/rust-worker.md>) · [host-boundaries](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/design/host-boundaries.md>) · [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/examples/rust-worker/README.md>) | Workspace [rust-worker-d1](<../../../docs/refs/cloudflare/rust-worker-d1.md>) · [rust-worker-d1](<../../../examples/rust-worker-d1/README.md>) | Observed [rust-worker-d1](<receipts/rust-worker-d1.json>) · [rust-worker](<receipts/rust-worker.json>).
- **05.3** Browser/Bun checks are actionable in the installation. Chrome streamed both isolation branches and Bun resolved both forms of asset on the workspace fixture. Installed [hosts](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/hosts.md>) | Workspace [browser-bun](<../../../docs/refs/wasm/browser-bun.md>) · [secondary-hosts](<../../../examples/secondary-hosts/README.md>) | Observed [browser](<receipts/browser.json>) · [bun](<receipts/bun.json>).
- **05.4** Node instantiated via both import paths and invalidated the old memory view. Deno type-checked and returned 42. No host imports in the test core. Installed [hosts](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/hosts.md>) · [js-host-probes](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/refined/js-host-probes.md>) | Workspace [hosts](<../../../docs/refs/wasm/hosts.md>) · [js-host-probes](<../../../docs/refs/wasm/refined/js-host-probes.md>) | Observed [js-host-probes](<receipts/js-host-probes.json>).
- **05.5a** Node linked the Preview 1 import, with a missing-import control, and started the command successfully. Installed [diagnose](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/guides/diagnose.md>) · [hosts](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/hosts.md>) · [diagnose](</Users/asmith/.agents/skills/wasm-engineering/examples/diagnose/README.md>) | Workspace [diagnose](<../../../docs/refs/guides/diagnose.md>) · [hosts](<../../../docs/refs/wasm/hosts.md>) · [diagnose](<../../../examples/diagnose/README.md>) | Observed [diagnose](<receipts/diagnose.json>).
- **05.5b** The installed guide specifies a CLI smoke. The workspace runs _start under Wasmtime with zero preopens and records output and exit status. Installed [hosts](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/hosts.md>) | Workspace [wasmtime-preview1](<../../../docs/refs/wasm/wasmtime-preview1.md>) · [secondary-hosts](<../../../examples/secondary-hosts/README.md>) | Observed [wasmtime-preview1](<receipts/wasmtime-preview1.json>).
- **05.6** The installed host-selection procedure describes native and transpiled hosts. Both returned 42 using the workspace component. Installed [hosts](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/hosts.md>) | Workspace [component-compose](<../../../docs/refs/wasm/component-compose.md>) · [secondary-hosts](<../../../examples/secondary-hosts/README.md>) | Observed [component-compose](<receipts/component-compose.json>).
- **05.7** Configuration and smoke instructions support a hosted checklist. All executed HTTP requests used loopback. Installed [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/rust-worker.md>) · [rust-module-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/rust-module-worker.md>) · [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/examples/rust-worker/README.md>) | Workspace [release-and-observe](<../../../docs/refs/cloudflare/release-and-observe.md>) · [worker-release](<../../../examples/worker-release/README.md>).

## Flow 06

[06 · Test correctness, compatibility, and upgrades](<../../flows/06-test-and-upgrade.md>)

| Case | Host | Artifact | Installed grade and vector | Workspace grade and vector |
| --- | --- | --- | --- | --- |
| 06.1 | local workerd | Rust module with JS glue and generated Rust Worker | P · `2 2 2 2 2 2 1 2` | R · `3 3 3 2 3 3 3 3` |
| 06.2 | Chromium, Bun, Wasmtime, Node.js via jco | core modules, Preview 1 command, component and transpiled ESM | P · `1 1 2 1 1 1 1 2` | R · `3 3 3 2 3 3 3 3` |
| 06.3 | Cloudflare Workers | Go/TinyGo core and matching glue | P · `2 2 3 2 2 2 2 2` | P · `2 2 3 2 2 2 2 2` |
| 06.4 | hosted Workers | staged Worker version and runtime settings | P · `1 1 2 1 1 1 1 2` | G · `2 2 2 2 1 2 2 2` |

| Prompt | Expected direct route | Installed retrieval (rank) / classification | Workspace retrieval (rank) / classification |
| --- | --- | --- | --- |
| Positive — Test a Wrangler upgrade for a Rust guest and a full Rust Worker. I need to compare both releases and reject mismatched glue. | compatibility-upgrades | rust-worker (absent) / tinygo-worker | rust-worker (2) / no-applicable-route |
| Nearby — Our existing generated Rust Worker is fine. Rehearse rolling back a release that wrote to D1. | release-and-observe | rust-worker (absent) / no-applicable-route | rust-worker-d1 (3) / no-applicable-route |

- **Positive runtime check.** Six local configuration/fixture combinations passed. Swapping in mismatched glue returned 422. [worker-compat (workspace only)](<receipts/worker-compat.json>)
- **Nearby runtime check.** Restoring A after B returned 500 succeeded and read B’s D1 record. [release (workspace only)](<receipts/release.json>)

- **06.1** The installed runners cover one release. Workspace exercises two Wrangler versions and a registry toggle for two fixtures, plus 422 for the deliberate mismatch. Installed [rust-module-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/rust-module-worker.md>) · [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/rust-worker.md>) · [rust-module](</Users/asmith/.agents/skills/wasm-engineering/examples/rust-module/README.md>) · [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/examples/rust-worker/README.md>) | Workspace [compatibility-upgrades](<../../../docs/refs/cloudflare/compatibility-upgrades.md>) · [worker-compat](<../../../examples/worker-compat/README.md>) | Observed [rust-module](<receipts/rust-module.json>) · [rust-worker](<receipts/rust-worker.json>) · [worker-compat](<receipts/worker-compat.json>).
- **06.2** Workspace R covers smoke controls on the named single runtime versions. A second set of secondary runtime versions is needed for an upgrade verdict. Installed [hosts](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/hosts.md>) · [js-host-probes](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/refined/js-host-probes.md>) | Workspace [browser-bun](<../../../docs/refs/wasm/browser-bun.md>) · [wasmtime-preview1](<../../../docs/refs/wasm/wasmtime-preview1.md>) · [component-compose](<../../../docs/refs/wasm/component-compose.md>) · [secondary-hosts](<../../../examples/secondary-hosts/README.md>) | Observed [browser](<receipts/browser.json>) · [bun](<receipts/bun.json>) · [component-compose](<receipts/component-compose.json>) · [js-host-probes](<receipts/js-host-probes.json>) · [wasmtime-preview1](<receipts/wasmtime-preview1.json>).
- **06.3** Matching compiler/glue starts locally. No second Go/TinyGo compiler and Wrangler pair was exercised. Installed [go-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/go-worker.md>) · [tinygo-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/tinygo-worker.md>) · [go](</Users/asmith/.agents/skills/wasm-engineering/examples/go/README.md>) · [tinygo](</Users/asmith/.agents/skills/wasm-engineering/examples/tinygo/README.md>) | Workspace [go-worker](<../../../docs/refs/cloudflare/go-worker.md>) · [tinygo-worker](<../../../docs/refs/cloudflare/tinygo-worker.md>) · [go](<../../../examples/go/README.md>) · [tinygo](<../../../examples/tinygo/README.md>) | Observed [go](<receipts/go.json>) · [tinygo](<receipts/tinygo.json>).
- **06.4** Installed local smoke offers a starting point. Workspace describes staged version checks. Hosted compatibility-date changes lack an executed pair. Installed [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/rust-worker.md>) · [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/examples/rust-worker/README.md>) | Workspace [release-and-observe](<../../../docs/refs/cloudflare/release-and-observe.md>) · [worker-release](<../../../examples/worker-release/README.md>).

## Flow 07

[07 · Measure and optimize size and performance](<../../flows/07-measure-and-optimize.md>)

| Case | Host | Artifact | Installed grade and vector | Workspace grade and vector |
| --- | --- | --- | --- | --- |
| 07.1 | local workerd | JS baseline, raw core, Binaryen core, and upload bundles | R · `2 3 3 2 3 3 1 3` | R · `2 3 3 2 3 3 1 3` |
| 07.2 | local workerd | JS CPU profile and Rust core with TS | P · `2 2 2 2 2 2 1 2` | R · `2 3 3 2 3 3 2 3` |
| 07.3 | hosted Workers | upload bundle and production profiles | G · `1 1 2 2 1 1 1 2` | G · `2 1 2 2 1 2 2 2` |
| 07.4 | browser, JS runtimes, Wasmtime | core and component benchmarks | P · `1 1 2 1 1 1 1 2` | P · `1 1 2 1 1 1 1 2` |

| Prompt | Expected direct route | Installed retrieval (rank) / classification | Workspace retrieval (rank) / classification |
| --- | --- | --- | --- |
| Positive — Measure the size, first request and warm throughput of the same Worker in JavaScript, raw Wasm and post-link optimized Wasm. | measure | measure (1) / tinygo-worker | measure (1) / no-applicable-route |
| Nearby — Before any optimization, why does this Wasm fail to instantiate with a missing function import? | diagnose | diagnose (1) / no-applicable-route | diagnose (1) / no-applicable-route |

- **Positive runtime check.** The three variants matched the checksum; the receipt records fresh-process and warm measurements. [benchmark (shared fixtures)](<receipts/benchmark.json>)
- **Nearby runtime check.** Supplying fixture.increment corrected the link failure and returned 42. [diagnose (shared fixtures)](<receipts/diagnose.json>)

- **07.1** Equal checksum on all variants. The core shrank from 95 to 90 bytes while the emitted bundle grew from 737 to 768 bytes. Installed [measure](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/guides/measure.md>) · [benchmark](</Users/asmith/.agents/skills/wasm-engineering/examples/benchmark/README.md>) | Workspace [measure](<../../../docs/refs/guides/measure.md>) · [benchmark](<../../../examples/benchmark/README.md>) | Observed [benchmark](<receipts/benchmark.json>).
- **07.2** The arithmetic fixture omits UTF-8 scanning, copies and profiling. The workspace scanner measures two payload sizes and preserves the CPU profile. Installed [measure](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/guides/measure.md>) · [benchmark](</Users/asmith/.agents/skills/wasm-engineering/examples/benchmark/README.md>) | Workspace [hot-path-port](<../../../docs/refs/cloudflare/hot-path-port.md>) · [worker-hot-path](<../../../examples/worker-hot-path/README.md>) | Observed [benchmark](<receipts/benchmark.json>) · [hot-path](<receipts/hot-path.json>).
- **07.3** The guides identify hosted timing and profiling constraints. Neither target has a production profile or latency distribution for this workload. Installed [measure](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/guides/measure.md>) | Workspace [hot-path-port](<../../../docs/refs/cloudflare/hot-path-port.md>) · [release-and-observe](<../../../docs/refs/cloudflare/release-and-observe.md>) · [worker-hot-path](<../../../examples/worker-hot-path/README.md>).
- **07.4** General measurement discipline transfers, but the required non-Workers cost and profiling measurements are absent. Installed [host-boundaries](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/design/host-boundaries.md>) · [measure](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/guides/measure.md>) | Workspace [host-boundaries](<../../../docs/refs/wasm/design/host-boundaries.md>) · [measure](<../../../docs/refs/guides/measure.md>) · [secondary-hosts](<../../../examples/secondary-hosts/README.md>).

## Flow 08

[08 · Diagnose failures and observe production behavior](<../../flows/08-diagnose-and-observe.md>)

| Case | Host | Artifact | Installed grade and vector | Workspace grade and vector |
| --- | --- | --- | --- | --- |
| 08.1 | Node.js | valid and truncated core modules and WASI Preview 1 command | R · `3 3 3 2 3 3 3 3` | R · `3 3 3 2 3 3 3 3` |
| 08.2 | local workerd | generated Rust Worker, release package and structured logs | P · `2 2 3 2 2 2 3 3` | R · `3 3 3 2 3 3 3 3` |
| 08.3 | WAC, Wasmtime, Node.js via jco | provider and consumer components and generated ESM | P · `1 1 2 1 1 1 1 2` | R · `3 3 3 2 3 3 3 3` |
| 08.4 | hosted Workers | Wasm bundle and operational telemetry | P · `1 1 1 1 1 1 1 2` | G · `2 1 2 2 1 2 2 2` |

| Prompt | Expected direct route | Installed retrieval (rank) / classification | Workspace retrieval (rank) / classification |
| --- | --- | --- | --- |
| Positive — A deployed Rust Wasm Worker started returning 500. How do I correlate a request with the guest failure and the release that produced it? | release-and-observe | rust-worker (absent) / tinygo-worker | rust-worker (2) / no-applicable-route |
| Nearby — Our guest never started. Help identify why its binary is truncated or its imports are unresolved. | diagnose | diagnose (1) / no-applicable-route | diagnose (1) / no-applicable-route |

- **Positive runtime check.** The local rehearsal correlated release B’s 500 with request ID, guest stage and digest. Hosted log collection remains open. [release (workspace only)](<receipts/release.json>)
- **Nearby runtime check.** Malformed bytes raised CompileError before instantiation. Missing callable imports raised LinkError. [diagnose (shared fixtures)](<receipts/diagnose.json>)

- **08.1** The negative cases distinguish validation from linking. Correcting the callable produces 42 and providing WASI starts the command. Installed [diagnose](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/guides/diagnose.md>) · [diagnose](</Users/asmith/.agents/skills/wasm-engineering/examples/diagnose/README.md>) | Workspace [diagnose](<../../../docs/refs/guides/diagnose.md>) · [diagnose](<../../../examples/diagnose/README.md>) | Observed [diagnose](<receipts/diagnose.json>).
- **08.2** A dry-run with the Rust build hook removed failed on build/index.js. The restored configuration served 200 and 42. Only the workspace exercised a guest error correlated with a release, request and artifact. Installed [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/rust-worker.md>) · [diagnose](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/guides/diagnose.md>) · [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/examples/rust-worker/README.md>) | Workspace [release-and-observe](<../../../docs/refs/cloudflare/release-and-observe.md>) · [rust-worker](<../../../docs/refs/cloudflare/rust-worker.md>) · [worker-release](<../../../examples/worker-release/README.md>) · [rust-worker](<../../../examples/rust-worker/README.md>) | Observed [entry-recovery](<receipts/entry-recovery.json>) · [release](<receipts/release.json>) · [rust-worker](<receipts/rust-worker.json>).
- **08.3** The installed procedure inspects a world. Workspace identifies the WAC mismatch and verifies the compatible replacement in both runtimes. Installed [hosts](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/hosts.md>) | Workspace [component-compose](<../../../docs/refs/wasm/component-compose.md>) · [secondary-hosts](<../../../examples/secondary-hosts/README.md>) | Observed [component-compose](<receipts/component-compose.json>).
- **08.4** The installation helps distinguish phases. The workspace describes hosted log correlation and version identity. No live hosted telemetry was sampled. Installed [measure](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/guides/measure.md>) · [diagnose](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/guides/diagnose.md>) | Workspace [release-and-observe](<../../../docs/refs/cloudflare/release-and-observe.md>) · [worker-release](<../../../examples/worker-release/README.md>).

## Flow 09

[09 · Secure the host–guest boundary and supply chain](<../../flows/09-boundary-and-provenance.md>)

| Case | Host | Artifact | Installed grade and vector | Workspace grade and vector |
| --- | --- | --- | --- | --- |
| 09.1 | local workerd, Node.js | raw core module, allowlist, and packaged JS/Wasm | P · `1 1 2 2 1 1 1 2` | R · `3 3 3 2 3 3 3 3` |
| 09.2 | Wasmtime | WASI Preview 1 command and store resource policies | G · `1 1 2 2 1 1 2 2` | G · `2 1 2 2 1 2 2 2` |
| 09.3 | Chromium | served core module with shared memory | P · `1 1 2 1 1 1 1 2` | P · `2 2 2 2 2 2 1 2` |
| 09.4 | hosted Workers, cross-host build chain | packaged dependency provenance | Gap · `0 0 0 0 0 0 0 0` | P · `2 2 2 2 1 2 1 2` |

| Prompt | Expected direct route | Installed retrieval (rank) / classification | Workspace retrieval (rank) / classification |
| --- | --- | --- | --- |
| Positive — Gate a third-party Worker guest before starting it. Deny an unexpected import, bound its input and verify both packaged artifact hashes. | guest-capabilities | go-worker (absent) / tinygo-worker | guest-capabilities (1) / no-applicable-route |
| Nearby — Our trusted guest has the right imports. How should we release its allocated UTF-8 buffers after a call? | abi-memory | abi-memory (1) / no-applicable-route | guest-capabilities (4) / no-applicable-route |

- **Positive runtime check.** The denied import did not start the guest. Two oversized bodies were rejected and both package tamper checks failed as expected. [security (workspace only)](<receipts/security.json>)
- **Nearby runtime check.** The ABI fixture returned zero outstanding allocations after normal operation, guest rejection and decoding failure. [worker-abi (workspace only)](<receipts/worker-abi.json>)

- **09.1** Installed import inspection provides no package integrity check. Workspace exercises allow/deny before start, HTTP 413 and independent JS/Wasm digest failures. Installed [host-boundaries](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/design/host-boundaries.md>) · [diagnose](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/guides/diagnose.md>) · [diagnose](</Users/asmith/.agents/skills/wasm-engineering/examples/diagnose/README.md>) | Workspace [guest-capabilities](<../../../docs/refs/cloudflare/guest-capabilities.md>) · [worker-security](<../../../examples/worker-security/README.md>) | Observed [diagnose](<receipts/diagnose.json>) · [security](<receipts/security.json>).
- **09.2** The command grants zero preopens. A guest attempting a denied file read, exhausting fuel, or hitting a memory or time limit remains untested. Installed [host-boundaries](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/design/host-boundaries.md>) · [hosts](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/hosts.md>) | Workspace [host-boundaries](<../../../docs/refs/wasm/design/host-boundaries.md>) · [wasmtime-preview1](<../../../docs/refs/wasm/wasmtime-preview1.md>) · [secondary-hosts](<../../../examples/secondary-hosts/README.md>) | Observed [wasmtime-preview1](<receipts/wasmtime-preview1.json>).
- **09.3** Only the workspace runs isolated/shared versus fallback memory. Neither tests scheduling and resource enforcement across browser workers. Installed [host-boundaries](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/design/host-boundaries.md>) · [hosts](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/hosts.md>) | Workspace [browser-bun](<../../../docs/refs/wasm/browser-bun.md>) · [host-boundaries](<../../../docs/refs/wasm/design/host-boundaries.md>) · [secondary-hosts](<../../../examples/secondary-hosts/README.md>) | Observed [browser](<receipts/browser.json>).
- **09.4** No installed procedure establishes package identity. Workspace detects local byte changes, while signature verification and hosted policy enforcement remain open. Installed [host-boundaries](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/design/host-boundaries.md>) | Workspace [guest-capabilities](<../../../docs/refs/cloudflare/guest-capabilities.md>) · [worker-security](<../../../examples/worker-security/README.md>) | Observed [security](<receipts/security.json>).

## Flow 10

[10 · Deploy, operate, and roll back](<../../flows/10-release-and-recover.md>)

| Case | Host | Artifact | Installed grade and vector | Workspace grade and vector |
| --- | --- | --- | --- | --- |
| 10.1 | local workerd | packaged Rust Worker and reused local D1 directory | Gap · `0 0 0 0 0 0 0 0` | R · `3 3 3 2 3 3 3 3` |
| 10.2 | hosted Workers | upload bundle, deployment version, traffic and D1 | Gap · `0 0 0 0 0 0 0 0` | G · `2 2 2 2 1 2 2 2` |
| 10.3 | browser, other serverless hosts, standalone Wasm hosts | released Wasm and host-specific packaging | Gap · `0 0 0 0 0 0 0 0` | Gap · `0 0 0 0 0 0 0 0` |

| Prompt | Expected direct route | Installed retrieval (rank) / classification | Workspace retrieval (rank) / classification |
| --- | --- | --- | --- |
| Positive — Rehearse restoring a known-good Wasm Worker release after its successor writes to D1 and returns an error. Which state survives rollback? | release-and-observe | diagnose (absent) / tinygo-worker | release-and-observe (1) / no-applicable-route |
| Nearby — Keep the release fixed. Test that a stored D1 record is still present after a local Rust Worker restart. | rust-worker-d1 | rust-worker (absent) / tinygo-worker | rust-worker-d1 (1) / no-applicable-route |

- **Positive runtime check.** Local HTTP went 200 to 500 to 200. The same persistence directory retained B’s record. [release (workspace only)](<receipts/release.json>)
- **Nearby runtime check.** With the release fixed, three records survived a local process restart. [rust-worker-d1 (workspace only)](<receipts/rust-worker-d1.json>)

- **10.1** Installed build/dry-run ends before promotion or recovery. Workspace rehearses A to B to A on local workerd with persistent D1. Installed [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/rust-worker.md>) · [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/examples/rust-worker/README.md>) | Workspace [release-and-observe](<../../../docs/refs/cloudflare/release-and-observe.md>) · [worker-release](<../../../examples/worker-release/README.md>) | Observed [release](<receipts/release.json>).
- **10.2** Only the workspace supplies a staging and rollback runbook with traffic and persistent-data checkpoints. No hosted deployment was authorized or executed. Installed [rust-worker](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/cloudflare/rust-worker.md>) | Workspace [release-and-observe](<../../../docs/refs/cloudflare/release-and-observe.md>) · [worker-release](<../../../examples/worker-release/README.md>).
- **10.3** Both stop at loading or running. There is no release-and-restore workflow for the other edge, browser or standalone targets. Installed [hosts](</Users/asmith/.agents/skills/wasm-engineering/docs/refs/wasm/hosts.md>) | Workspace [hosts](<../../../docs/refs/wasm/hosts.md>) · [secondary-hosts](<../../../examples/secondary-hosts/README.md>).

## Remaining gaps

- The installation lacks the workspace’s dedicated P0/P1/P2 guides and examples. The first upgrade prompt ranked the workspace compatibility guide second, and the incident prompt ranked release observability second. The nearby question about a trusted guest’s buffer ownership ranked the general ABI guidance fourth.
- The four workspace secondary-host scenarios cover one version per runtime. Further evidence would require paired runtime upgrades, actual browser worker scheduling, component resources/string ownership, and enforced WASI resource limits.
- Hosted traffic shifts, real version rollback, hosted telemetry and D1 schema recovery have guidance only. The local release fixture changes configuration while sharing the same guest Wasm bytes.
- The local hot-path profile sampled the scanner 149 times out of 385. Both Wasm variants missed the large-request p95 budget. The recommendation for this fixture is to keep the JavaScript implementation. [Profile](receipts/hot-path-baseline.cpuprofile) · [Budget and timings](receipts/hot-path.json)
- Arbitrary instruction-level rewrites, signed build provenance, and release/recovery on other edge or standalone hosts have no end-to-end fixture.

All quantitative results apply to the samples, versions and hosts recorded in the linked receipts.
