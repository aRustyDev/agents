# WASM Engineering verification report

Verification completed on December 3, 2026. The artifact is the standalone [WASM Engineering skill](../SKILL.md). Its canonical OKF corpus lives under [docs/refs](../docs/refs/index.md), and the [maintainer guide](../maintainers/README.md) documents reproduction.

## Source acquisition

Attempted all **186 seed URLs** and 64 official or gap-driven discoveries. The reviewed manifest records 245 successful fetches, five inaccessible pages, one observed HTTP redirect, one canonical duplicate, three archived repositories, and the Lucet to Wasmtime succession. Of the original seeds, 181 fetched successfully. There are 244 unique captured records, six refined references, and 20 distilled references including the Workers P0 and P1 and secondary host P2 guides. A source with unclear reuse terms has a cited summary or scope card. Captures that include licensed excerpts identify the author and source license. [Initial URL inventory](../maintainers/url-inventory.json) · [Reviewed source manifest](../maintainers/sources.json) · [Coverage and searches](coverage.md)

## OKF validation

The pinned official v0.3 validator reports conformance for the current corpus. Its informational notes identify the `id` mirror used by lore_okf. The graph pilot's single intentional missing link generated its expected warning. [Official validator report](okf.json) · [Project contract](contract.json) · [Pilot validation](pilot-okf.json)

## Graph and occurrences

Most capture cards are linked through the untyped source index, which is visible to a reader and outside typed graph edge counts. The pilot records one cross-topic typed edge, two separate occurrences of that edge, a navigation-only backlink, and a missing target. The recorded upstream lore_okf suite passed 16 tests. The current local suite passed eight corpus maintenance and workflow review tests. [Graph](graph.json) · [Stats](stats.json) · [Orphans](orphans.json) · [Source-located backlinks](body-backlinks.json) · [Pilot backlinks](pilot-backlinks.json) · [Tool fingerprint](../maintainers/lore-okf-lock.json) · [Word inventory](vocabulary.json) · [Glossary occurrences](glossary-occurrences.json)

## OpenLore serving

OpenLore 0.8.0 served the single `/docs/refs` docset for the temporary read-only test identity. The test listed the docset, compared served content with local files, followed a cross-topic reference, and confirmed denial outside the read grant. [Pilot serving](pilot-serving.json) · [Corpus serving](serving.json)

## QMD retrieval

The original QMD 2.9.0 run indexed the pilot and 267 canonical Markdown files using the pinned EmbeddingGemma GGUF model. The pilot found its expected page first by both lexical and semantic search. The five matrix queries returned their expected references in the top five for both modes. The supplemental diagnostic query returned its expected page first in vector search and outside the lexical top five. Full-document reads passed for every expected path. Each refined reference has five non-self vector neighbors in the report. [Pilot retrieval](pilot-qmd.json) · [Corpus retrieval and neighborhoods](qmd.json) · [Semantic review](semantic-review.md)

## Skill validation and navigation

Skill Creator's validator passed. The bundled lore_okf WASM navigation fixture passed at 95% one hop and 100% within two. All distilled concepts are directly linked from `SKILL.md`. An independent evaluator selected the TinyGo route and reproduced the result, then selected the ordinary Worker route for a JavaScript-only request. [Bundled fixture audit](upstream-wasm-audit.json) · [Distilled audit](audit.json) · [Forward-test evidence](forward-tests.md)

## Workflow tests

| Workflow | Verified result |
| --- | --- |
| Standard Go module | Go 1.27.4, `js/wasm`, and matched glue. Seven local requests returned HTTP 200 with body `42`. [Receipt](../examples/go/smoke-receipt.json) |
| TinyGo module | TinyGo 0.45.0, `wasm` reactor output, and matched glue. Seven local requests returned HTTP 200 with body `42`. The default command trapped when called after it exited. [Receipt](../examples/tinygo/smoke-receipt.json) |
| Rust module | Rust 1.100.1, `wasm32-unknown-unknown`, wasm-bindgen 0.2.130, and TypeScript. The bundled module matched the generated binary. Three local requests returned HTTP 200 with body `42`. [Receipt](../examples/rust-module/receipt.json) |
| Complete Rust Worker | Rust 1.100.1, workers-rs and worker-build 0.9.0. The missing build entry reproduced, then three requests returned HTTP 200 with body `42` after restoring the build path. [Receipt](../examples/rust-worker/receipt.json) |
| Binary diagnosis | wasm-tools 1.264.0 and Node.js 26.14.0 reproduced missing imports and a truncated-binary error. The corrected import returned `42`, and the WASI Preview 1 example exited successfully under Node. [Receipt](../examples/diagnose/receipt.json) |
| Local measurement | All 999 loopback responses matched the expected checksum. Binaryen 133 reduced Wasm bytes from 95 to 90 in this workload. The complete bundle grew from 737 to 768 bytes, and the optimized variant's warm throughput was lower in the recorded run. [Receipt](../examples/benchmark/benchmark-receipt.json) |

The Workers tests used Wrangler 4.170.0 and workerd 1.20261129.1 with compatibility date 2026-12-01. The [runner receipts](runner/) record a second consolidated smoke run.

## Workers P0 acceptance

| Scenario | Observed local result |
| --- | --- |
| Worker ABI | The 12-byte UTF-8 sample matched the JavaScript reference. The guest call grew memory by exactly 65,536 bytes in the growth case. Two requests overlapped in one isolate and returned separate results. Every success and error case ended with zero guest allocations. [ABI receipt](worker-p0/worker-abi.json) |
| Compatibility | Two clean builds matched for both Rust fixtures. The dry-run bundle comparisons accounted for the generated README timestamp and source-map directory paths. All six configuration cases returned HTTP 200 and `42` across Wrangler 4.169.0, 4.170.0, and 4.170.0 with the legacy module registry. Mismatched glue returned HTTP 422 with a diagnostic naming `./index_bg.js`. [Compatibility receipt](worker-p0/worker-compat.json) |
| Rust Worker with D1 | The migration applied locally. A malformed write returned HTTP 400 and preserved the previous value. The original record and both distinct concurrent writes survived a workerd restart. [D1 receipt](worker-p0/rust-worker-d1.json) |

## Workers P1 acceptance

| Scenario | Observed local result |
| --- | --- |
| Release and rollback rehearsal | A returned HTTP 200, B returned the synthetic guest error with HTTP 500, and restored A returned HTTP 200. The captured log matched the request ID, release label, stage, and packaged Wasm digest. A read the record written by B from the reused local D1 directory. [Release receipt](worker-p1/release.json) |
| Capability and provenance | The denied Wasm import left the start callback untouched. The matching policy ran the callback. Both oversized request forms reached the HTTP 413 guard before instantiation. Independently modifying the packaged Wasm and JavaScript each failed the SHA-256 check. [Capability receipt and manifest](worker-p1/security.json) |
| Hot-path port | The baseline profile sampled `countMatchingLines` 140 times out of 382 samples. All three variants returned identical counts on the small batch (533 bytes) and large batch (146,381 bytes). The optimizer preserved the tested import/export inventory and the named custom sections. [Benchmark receipt](worker-p1/hot-path.json) · [Baseline CPU profile](worker-p1/hot-path-baseline.cpuprofile) |

The optimized port's large-batch warm p95 was 6.77 ms versus 7.23 ms for JavaScript. Its small-batch p95 was 3.29 ms versus 2.46 ms. Both Wasm variants missed the example's latency budget, so this run favors keeping the JavaScript path. Binaryen increased the compiled Wasm from 577 to 845 bytes for this build. The timings apply to loopback HTTP on the recorded host.

## Secondary hosts P2 acceptance

| Scenario | Observed local result |
| --- | --- |
| Chromium core module | Chrome Dev 160.0.8171.0 streamed the Wasm with the actual JS import and `application/wasm` in both header configurations. The isolated page exposed shared memory and the fallback used the regular core module. Both returned `42`. [Receipt](secondary-hosts/browser.json) |
| Bun asset and bundle | Bun 1.4.5 returned `42` from source and from the emitted JS and Wasm. The relative bundled asset preserved the source bytes. [Receipt](secondary-hosts/bun.json) |
| Wasmtime Preview 1 | Wasmtime 51.0.0 ran the `sched_yield` command with zero preopens, empty output, and exit status 0. [Receipt](secondary-hosts/wasmtime-preview1.json) |
| WIT composition | WAC 0.12.0 joined the valid provider and consumer and rejected the same-name `s64` provider. The closed component returned `42` in Wasmtime 51.0.0 and through jco 1.43.0 ESM and core Wasm in Node 26.14.0. [Receipt](secondary-hosts/component-compose.json) |

All four ran on macOS arm64 with wasm-tools 1.264.0. The secondary-host examples use authored WAT and WIT. [Reproduction commands](../examples/secondary-hosts/README.md) · [Workflow coverage review](../tests/flows/TAXONOMY.md)

## Signed staging package

The dedicated Worker accepted an inactive version tagged with the signed manifest digest. A separate version read returned the expected entry JS, generated glue and Wasm bytes. The deployment listed the original version at 100% both before and after upload. The local controls cover a changed file in each role, a changed manifest and a valid signature from another certified signer. [Verification and recovery procedure](../examples/worker-security/README.md) · [Local controls](worker-p0/signed-package-controls.json) · [Hosted receipt](worker-p0/signed-staging-version.json)

## First-request latency investigation

Of 20 first requests per arm, 0 scanner and 0 no-op requests exceeded 500 ms. The median paired scanner-minus-no-op latency was +1.7 ms (95% interval -1.6 to +5.1 ms). Neither matched arm reproduced the historical miss. The 20 observations per arm give a descriptive 95% upper bound of 16.1% on the exceedance rate. Both original misses were in ARN and all matched pairs were in CDG. The original two outliers remain unattributed. No port qualified. Large warm p95 CPU was 1 ms for JS, 4 ms for Rust, 8 ms for Go and 4 ms for TinyGo. JS missed the 200 ms small warm latency limit at 408.7 ms p95. [Four-language gate table and recovery](worker-p0/first-request-study.md) · [Raw receipt](worker-p0/hosted-first-request.json)

## Small warm latency investigation

Across eight blocks in IAD and EWR, scanner client p95 was 99.4 ms and no-op p95 was 81.5 ms against a 200 ms budget. The scanner exceeded 200 ms on 1 of 64 requests and the no-op on 0 of 64. On the one slow scanner request, the binding round trip alone took 202.7 ms. [Block and segment results](worker-p0/small-warm-study.md) · [Raw evidence](worker-p0/hosted-small-warm.json)

## Remaining evidence gaps

In the original four-language cohort, **none of the three ports qualified.** Large warm p95 was 2 ms CPU and 135.1 ms client latency for JS, 6 ms CPU and 136.1 ms client latency for Rust, 15 ms CPU and 137.0 ms client latency for Go, and 4 ms CPU and 138.9 ms client latency for TinyGo. Rust and TinyGo met all absolute budgets. Neither cleared the large-request improvement gates. Two of four JS first requests exceeded 500 ms. The slowest took 666 ms on an isolate serving its 24th scan. This comparison covers a single private Workers service binding, two fixed log payloads, and one fresh guest instance per Wasm request. The original D1 rehearsal version served 100% of traffic again after the run. [Hosted hot-path receipt](worker-p0/hosted-hot-path.json) · [Runbook](../examples/worker-hot-path/README.md) Other browser engines, browser thread scheduling, WASI Preview 2 command or HTTP worlds, and cross-toolchain portability remain open. Some source cards provide discovery context because source claims lack a pinned host or reproducible test. [Coverage and searches](coverage.md)

## Mixed Rust Worker rollout with D1

On the expanded schema, two deployed Rust versions shared traffic 50/50. Each wrote a distinct row and read both rows. A final independent readback confirmed original A at 100%, A’s NULL writer marker, B’s explicit marker and the previous rehearsal row. A separate comparison held the JS, Wasm, bindings and compatibility date fixed and toggled only `legacy_module_registry`. Baseline and candidate each returned 200 for identity and D1 lookup and 400 for the invalid write. The incompatible-schema stop ran on disposable local D1. [Hosted receipt](worker-p0/hosted-mixed-rollout.json) · [Runbook](../examples/worker-release/README.md)
