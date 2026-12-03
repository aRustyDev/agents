# WASM Engineering verification report

Verification completed on December 3, 2026. The artifact is the standalone [WASM Engineering skill](../SKILL.md). Its canonical OKF corpus lives under [docs/refs](../docs/refs/index.md), and the [maintainer guide](../maintainers/README.md) documents reproduction.

## Source acquisition

Attempted all **186 seed URLs** and 64 official or gap-driven discoveries. The reviewed manifest records 245 successful fetches, five inaccessible pages, one observed HTTP redirect, one canonical duplicate, three archived repositories, and the Lucet to Wasmtime succession. Of the original seeds, 181 fetched successfully. There are 244 unique captured records, six refined references, and 11 distilled references. A source with unclear reuse terms has a cited summary or scope card. Captures that include licensed excerpts identify the author and source license. [Initial URL inventory](../maintainers/url-inventory.json) · [Reviewed source manifest](../maintainers/sources.json) · [Coverage and searches](coverage.md)

## OKF validation

The pinned official v0.3 validator reported **zero errors and zero warnings** on 267 Markdown files. Its informational notes identify the `id` mirror used by lore_okf. The project contract check found zero invalid typed documents or unresolved corpus links. The graph pilot's single intentional missing link generated its expected warning. [Official validator report](okf.json) · [Project contract](contract.json) · [Pilot validation](pilot-okf.json)

## Graph and occurrences

The local graph has 261 typed concepts and 50 distinct typed concept edges. Most capture cards are linked through the untyped source index, which is visible to a reader and outside typed graph edge counts. The pilot records one cross-topic typed edge, two separate occurrences of that edge, a navigation-only backlink, and a missing target. The 16 upstream lore_okf tests and six maintenance tests passed. [Graph](graph.json) · [Stats](stats.json) · [Orphans](orphans.json) · [Source-located backlinks](body-backlinks.json) · [Pilot backlinks](pilot-backlinks.json) · [Tool fingerprint](../maintainers/lore-okf-lock.json) · [Word inventory](vocabulary.json) · [Glossary occurrences](glossary-occurrences.json)

## OpenLore serving

OpenLore 0.8.0 served the single `/docs/refs` docset for the temporary read-only test identity. The test listed the docset, compared served content with local files, followed a cross-topic reference, and confirmed denial outside the read grant. [Pilot serving](pilot-serving.json) · [Corpus serving](serving.json)

## QMD retrieval

QMD 2.9.0 indexed the pilot and 267 canonical Markdown files using the pinned EmbeddingGemma GGUF model. The pilot found its expected page first by both lexical and semantic search. The five matrix queries returned their expected references in the top five for both modes. The supplemental diagnostic query returned its expected page first in vector search and outside the lexical top five. Full-document reads passed for every expected path. Each refined reference has five non-self vector neighbors in the report. [Pilot retrieval](pilot-qmd.json) · [Corpus retrieval and neighborhoods](qmd.json) · [Semantic review](semantic-review.md)

## Skill validation and navigation

Skill Creator's validator passed. The bundled lore_okf WASM navigation fixture passed at 95% one hop and 100% within two. For the shipped skill, all **11 distilled concepts and 100% of normalized distilled prose** are one hop from `SKILL.md`. All four primary workflows have direct links. An independent evaluator selected the TinyGo route and reproduced the result, then selected the ordinary Worker route for a JavaScript-only request. [Bundled fixture audit](upstream-wasm-audit.json) · [Distilled audit](audit.json) · [Forward-test evidence](forward-tests.md)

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

## Remaining evidence gaps

Hosted Workers behavior is scoped to the platform's published documentation. Browser and Bun smoke tests, standalone Wasmtime execution, component/WIT runtime tests, and cross-toolchain portability remain open. Some source cards provide discovery context because source claims lack a pinned host or reproducible test. The glossary and coverage matrix identify where to verify those claims. [Coverage and searches](coverage.md)
