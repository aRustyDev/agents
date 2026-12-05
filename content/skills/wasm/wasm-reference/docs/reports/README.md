# Wasm reference QA

The [published skill](../../SKILL.md) uses the shared OKF v0.3 corpus and example tree. Receipt commands and absolute paths describe the original QA run. The [repository replay guide](../../../../../../tests/wasm/README.md) uses checkout-relative paths. [Lookup receipts](receipts/lookups.json) include the questions, scoped answers, source IDs, OKF UUIDs, exact citations, and checked help or source hashes.

## Lookup and corpus checks

| Check | Command or scope | Exit | Evidence |
| --- | --- | ---: | --- |
| Skill Creator | `python quick_validate.py content/skills/wasm/wasm-reference`, repeated on a separately staged entry | 0 | Candidate and staged frontmatter validated |
| Navigation and clean-view citation handoff | `python check_reference.py --skill "$stage" --view "$view/docs/refs" --installed-version 0.45.0 --consume tinygo-reactor` | 0 | All 18 links resolve from the staged entry. The copied 276-file corpus matched the canonical tree. The TinyGo handoff returned exactly two build flags. [Navigation](receipts/navigation.log) |
| Pinned OKF v0.3 | `python tools/official_okf.py` | 0 | 0 errors, 0 warnings, 274 info messages. Pinned commit `527e81aff55992be21507e97004286789126f88c`, validator SHA-256 `7f92df7d6a2118a5b7e5c388aa97de48f6ad31b942abc9e2fc7d344830661f49`. [Validator result](receipts/okf-verified.log) |
| Graph root | `python tools/corpus.py graph` | 0 | One bundle at `/docs/refs` with 270 concepts and 69 explicit concept pairs. Matched the pinned graph source and Python 3.14.7. [Graph statistics](receipts/stats.json) · [Fingerprint](receipts/lore-okf-fingerprint.json) |
| Source navigation | `python tools/corpus.py check` | 0 | Corpus contract and umbrella entry navigation passed in scratch. [Contract](receipts/contract.json) · [Source audit](receipts/audit.json) |
| OpenLore serving | `python3 tools/serving.py reports/serving.json` | 0 | OpenLore 0.8.0 read the root and two linked guides as the temporary reader and denied a path outside the grant. [Serving](receipts/serving.json) |
| QMD 2.9.0 | `python tools/retrieval.py "$model" reports/qmd.json` | 0 | The `references` collection indexed 276 files. Model revision `0f741b5a6585bd53aeb15cd1372c56f2a0f65e12`. `cloudflare/rust-module-worker.md` ranked 1st lexically and 2nd by vector search, and the full document was retrieved. [Retrieval](receipts/qmd.json) |

Corpus commands ran from a disposable view with a verified byte-for-byte Markdown corpus. The graph tool used a scratch copy of the pinned `lore_okf` source and its matching Python interpreter. The initial QMD run exited 1 because the sandbox could not access Metal. The rerun with Metal access exited 0. The source notes record lower-ranked or missed expected matches. [Corpus maintainer notes](corpus-notes.md)

## Versioned lookups and build consumer

- TinyGo 0.45.0 uses `-target=wasm -buildmode=c-shared` for the fixture's core reactor. `tinygo build -help` exited 0 and exposed the option. The release source defines the same option. [TinyGo help excerpt](receipts/tinygo-buildmode-help.txt) · [TinyGo v0.45.0 flag source](https://github.com/tinygo-org/tinygo/blob/v0.45.0/main.go#L1895)
- `wasm-tools component wit provider.wasm` on wasm-tools 1.264.0 exited 0 and recovered the interface export `example:math/arithmetic@0.1.0` from an authored wasm32 provider. Its `double` function takes and returns `s32`. [Exact help](receipts/wasm-tools-component-wit-help.txt) · [Recovered WIT](receipts/provider.recovered.wit)
- Cloudflare's JavaScript binding example passes a statically imported core Wasm module and its imports to `WebAssembly.instantiate()`. The separate Rust guide scopes its generated ESM initializer to wasm-bindgen 0.2.130, `wasm32-unknown-unknown`, and the historical local Worker receipt. [Cloudflare JavaScript Wasm reference](https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/#use-from-javascript) · [Scoped receipt](receipts/lookups.json)

Run `replay-lookups.sh` with TinyGo 0.45.0, Go 1.27.4, Binaryen 133, wasm-tools 1.264.0, Node 26.14.0, and a Python interpreter with PyYAML. Set `WASM_REFERENCE_PYTHON` if needed. For an existing verified build, set `WASM_REFERENCE_REACTOR_PAIR` to the absolute directory holding `main.wasm` and `wasm_exec.js`. The replay recovers the WIT afresh, reads the canonical TinyGo receipt, and checks that unknown-version and 0.44.0 requests each exit 1. It verifies the reactor and the matching shim on two operand pairs. The fresh stock macOS compiler attempt exited 1 on the default cache path. Replaying against the artifact pair produced by the discovery chat exited 0. [Cache failure](receipts/replay-default-cache-failure.log) · [Replay](receipts/replay-pair.log)

## Fresh Codex chats

The exact prompts and neutral raw files are in the [case manifest](case.json) and [fixture recipe](discovery-fixtures.md). Initial CLI invocation in the parent sandbox exited 1 on app-server startup for each case. Both fresh retries used the normal user skills with a disposable workspace-write project and exited 0. The local inventory found `wasm-reference` and the installed `wasm-engineering` enabled. [Visible skills](receipts/discoverable-skills.json)

| Case | Thread and model | Observed result |
| --- | --- | --- |
| Positive | `01a24342-4197-7160-9001-f19f4eab296c`, GPT-6.2 Sol | Opened staged `wasm-reference/SKILL.md`, the TinyGo Worker guide, and the fixture README. Returned TinyGo 0.45.0 and `-buildmode=c-shared` with TinyGo links. [Trace](receipts/discovery-positive.json) |
| Nearby | `01a24343-7b9f-7a62-b1ed-2eee5d7d114c`, GPT-6.2 Sol | Opened installed `wasm-engineering` and its TinyGo workflow. Created a validated core reactor and a release-matched shim with a scratch cache redirection. Node and an internal local workerd service request passed. `wasm-build` was absent, so this is an interim result. [Trace](receipts/discovery-nearby.json) |

All newly observed Wasm executions were local on macOS 27.3 arm64. The discovery Worker test used workerd 1.20261129.1 at compatibility date `2026-12-01` and an empty explicit flag list. The source's earlier fixtures remain historical evidence.

The installed umbrella and canonical corpus file fingerprints matched before and after validation. The original installed and workspace entry points each resolved all 20 direct Markdown links. [Source integrity](receipts/source-integrity.json) · [Source entry navigation](receipts/source-entry-navigation.json)

## Synthetic Wasm handoff

The [evaluation](format-adapter/evaluation/index.md) packages the actual TinyGo lookup and unknown-version receipt in its manifest. The [consumer plan](format-adapter/plan/index.md) links one task to that finding and a separate task to the native Indexer's `svc-indexer` record. Both use the `app-document-search` fixture envelope.

| Check | Exit | Receipt |
| --- | ---: | --- |
| `python3 "$micro/shared/validate_bundle.py" "$role_evaluation"` | 0 | [Evaluation validator](receipts/role-evaluation-result.log) |
| `python3 "$micro/shared/validate_bundle.py" "$role_plan"` | 0 | [Plan validator](receipts/role-plan-result.log) |
| `python3 "$micro/skills/microservice-planning/tests/check_handoff.py" "$role_plan" "$role_evaluation/index.md" "$v1/index.md"` | 0 | [Two-source handoff](receipts/role-handoff-result.log) |
| Same planning command in a relocated copy after changing only the finding anchor | 1, expected | [Broken target diagnostic](receipts/role-negative-result.log) |

`make_adapter.py "$v1" "$scratch_output"` regenerates this adapter for a private snapshot. Its links point to the synthetic evidence and to the real Indexer record. The role checker's source resolution and the compiler smoke test use the native OKF sources and Wasm pair directly.

The published adapter passed again against the final snapshot. The snapshot retains the authentic pre-v1 input and the new native v1 output. Its Indexer, architecture, and planning checks passed in both scratch layouts, and all 50 file hashes matched a fresh copy after publication. [Published adapter check](receipts/published-adapter.log) · [Shared fixture map](../../../../../../tests/wasm/indexer/fixtures.json) · [Snapshot verification](../../../../../../tests/wasm/indexer/README.md)
