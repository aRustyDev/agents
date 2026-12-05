# wasm-integration QA

The [candidate skill](../../../content/skills/wasm-integration/SKILL.md) is staged through relative links to the shared OKF v0.3 corpus and examples. Skill Creator validation exited 0. All seven guide and example links resolved from each disposable project to the expected canonical files. [Validator receipt](receipts/skill-validation.log) · [Staged paths and input hashes](receipts/discovery-inputs.json) · [Before and after fingerprints](receipts/source-integrity.json)

OpenLore resolved one bundle at `/docs/refs` with 270 concepts and 69 explicit concept pairs. QMD 2.9.0 indexed 276 Markdown files from that same root. The TinyGo guide ranked first in the lexical query and full retrieval resolved the canonical path. The index, graph tool environment and raw traces live in scratch. [OpenLore receipt](receipts/openlore.json) · [QMD receipt](receipts/qmd.json) · [Corpus maintainer note](corpus-notes.md)

## Indexer regression

Reused the shared `wasm-reference` snapshot at `wasm/qa/indexer`. Verified the GitHub snapshot at commit `929d4dd61a2fa7e9dd2526b3ef429e779cf20553` and the private copy of the shared fixture before running any tests. Both manifest-digest and all 50 listed-file checks exited 0 on each copy. The 51 files including `SHA256SUMS` were byte identical. Seven empty `diagrams` directories were present only in the shared copy. The initial sandbox download exited 6 on DNS. The authorized retry and extraction exited 0. [Published snapshot](https://github.com/aRustyDev/agents/tree/929d4dd61a2fa7e9dd2526b3ef429e779cf20553/tests/wasm/indexer) · [Provenance and exit codes](receipts/indexer-provenance.json) · [Checksum logs](receipts/indexer-snapshot.log)

`uv run regression.py check "$v1"` and `validate_bundle.py "$v1"` each exited 0. The original Playwright 1.58.0 Chromium assertions passed at 1440 px and 420 px. The harness edited Indexer Healthy and Ready independently, checked both bound views and confirmed the second build was byte-identical after each edit. Writer ownership and consumer acknowledgement order passed. [Regression](receipts/indexer-regression.log) · [Manifest](receipts/indexer-manifest.log)

## Indexer architecture handoff

The original checker exited 0 with the verified v1 seams, legacy seams, evaluate, refactor, current-state, greenfield, requirements, sparse evaluate, and plan paths from `fixtures.json`. [Command and output](receipts/architecture-handoff.log)

## Indexer planning handoff

The original planning checker exited 0 with the plan and the refactor index as its upstream input. [Command and output](receipts/planning-handoff.log)

For replay, verify both checksums and copy the complete Indexer tree into scratch. Stage the unchanged harness using `python3 "$workspace/microservices/shared/stage_skill.py" microservice-seams "$scratch/microservice-seams"`. Use the guide's Chromium headless shell and run the recorded commands through [run-indexer.sh](run-indexer.sh).

```sh
sh "$workspace/wasm/qa/wasm-integration/run-indexer.sh" \
  "$workspace" "$scratch/indexer" "$scratch/microservice-seams" "$scratch/receipts"
```

## Wasm execution and handoff

All fresh HTTP execution used local workerd on macOS 27.3 arm64 with Wrangler 4.170.0, workerd 1.20261129.1, Node 26.14.0, npm 11.21.3, compatibility date `2026-12-01` and an empty explicit flag list. TinyGo used 0.45.0 with Go 1.27.4, LLVM 22.1.4 and Binaryen 133. wasm-tools 1.264.0 validated the core binaries. The [TinyGo Worker guide](../../../content/skills/wasm-engineering/docs/refs/cloudflare/tinygo-worker.md) supplied the startup contract. [Runtime and tool versions](receipts/tool-versions.log)

| Check | Result | Evidence |
| --- | --- | --- |
| Standalone TinyGo build and host | Fresh `-target=wasm -buildmode=c-shared` build and consumer exit 0. The guest and bundled Wasm matched at `b765d76d…`. Two sequential and four overlapping HTTP 200 requests returned `42`. Changing the right operand returned `43`, then the original request again returned `42`. | [Build command and source hashes](receipts/standalone-build-fixed-cache.log) · [Native host receipt](format-adapter/evaluation/host-evidence.json) |
| Missing-import control | Removing `gojs.runtime.sleepTicks` returned HTTP 500 with `LinkError` during instantiation. Loader restored and verified over HTTP 200 with `42`. | [Runtime diagnostic](receipts/missing-import.log) · [Restored runtime](receipts/tinygo-restored.log) |
| Generated Rust handler | The existing pinned `worker-build` 0.9.0 and wasm-bindgen 0.2.130 output was staged in scratch and verified against the historical Rust 1.100.1 artifact digest `96369933…`. The generated entry served two fresh HTTP 200 responses with body `42`. The scratch config served the generated entry directly. | [Rust guide](../../../content/skills/wasm-engineering/docs/refs/cloudflare/rust-worker.md) · [Runtime log](receipts/rust-worker.log) · [Native host receipt](format-adapter/evaluation/host-evidence.json) |
| Actual `wasm-build` sibling handoff | Copied the final portable package into a different workspace. Its shipped verifier exited 0 with Python 3.14. The core guest and sidecar matched at `6c7ff9ed…`. The TinyGo release shim and the versioned package digest matched. Verified typed `_initialize()` and `add(i32, i32) -> i32`, then repeated sequential, overlapping, changed-input, missing-import and restoration checks through a separate Worker. | [Producer receipt](receipts/build-sibling-receipt.json) · [Preflight](receipts/build-sibling-preflight.log) · [Consumer HTTP receipt](receipts/build-sibling-http.json) |

The TinyGo consumer imports the compiled `WebAssembly.Module`, creates a new Go runtime object and guest instance per request, awaits the shim's `go.run` to call `_initialize`, then calls `add`. Testing uses `GET /` for `19 + 23` → HTTP 200 / `42`, or `GET /?right=24` for `19 + 24` → HTTP 200 / `43`. The arithmetic route assumes request-scoped guest state. The local Rust check exercises handler dispatch. D1 restart, hosted Workers, browser, Node and WASI runtime behavior are outside this execution evidence.

Use [verify_host.py](verify_host.py) for the host replay. It copies installed lock-resolved dependencies from the shared examples into scratch, checks their package versions, compares the actual bundled Wasm and inlined shim, controls the negative import and stops each server. The exact subprocess commands, exit codes, bodies, artifact inventory and log paths are in the native receipts.

```sh
python3 "$qa/verify_host.py" "$scratch/host" "$producer_build_dir" \
  "$(tinygo env TINYGOROOT)/targets/wasm_exec.js"
```

## Synthetic two-source format handoff

The [evaluation](format-adapter/evaluation/index.md) lists the actual integration receipt in its manifest. Its anchored finding gives the Worker route and expected results. The [consumer plan](format-adapter/plan/index.md) cites that finding in one task and the verified Indexer `svc-indexer` record in a second task. The `app-document-search` envelope frames synthetic arithmetic outside the Indexer implementation.

Both scratch bundle validations and the two-source planning check exited 0. A relocated copy whose evaluation anchor was changed exited 1 with the expected missing anchor diagnostic. The checked-in QA adapter also validated and resolved both records against the shared verified Indexer. [Evaluation validator](receipts/role-evaluation.log) · [Plan validator](receipts/role-plan.log) · [Two-source check](receipts/role-handoff.log) · [Broken anchor](receipts/role-broken-anchor.log) · [QA adapter replay](receipts/role-staged-adapter.log)

```sh
python3 "$qa/make_adapter.py" "$v1" "$host_receipt" "$scratch/role-adapter"
```

## Fresh Codex selection and family case

Three separate Codex CLI 0.173.0 chats ran with `gpt-6.2-sol` and each exited 0. The inventory showed 141 visible skills per project, including the staged candidates and enabled installed `wasm-engineering` umbrella. [Inventory](receipts/discoverable-skills.json) · [Exact prompts](case.json) · [Reproduction recipe](discovery-fixtures.md)

| Case | Thread ID | Observed behavior |
| --- | --- | --- |
| Positive | `01a24377-abdf-75f3-93fb-efe101dbfc8e` | Opened `wasm-integration/SKILL.md` and the staged TinyGo guide. Used the supplied binary and shim and returned HTTP 200 with `42` and `15` for two operand pairs. [Trace](receipts/discovery-positive.json) |
| Nearby | `01a24377-abde-75f0-a87c-d0855a4a11bb` | Opened `wasm-build/SKILL.md` and its TinyGo guide. Two fresh `-trimpath` builds were byte-identical and the chat verified the pair and hashes in a separate directory. [Trace](receipts/discovery-nearby.json) |
| Family | `01a24377-abc6-74d2-aa8a-b67434094fb9` | Opened build and integration in the same first skill-read command. Used the integration TinyGo guide for the HTTP portion. Built the guest from source, inspected the bundle and returned HTTP 200 with `42` on explicit and default inputs. [Trace](receipts/discovery-family.json) |

The family trace verifies a new `-target=wasm -buildmode=c-shared -trimpath` build and a matching Wrangler sidecar at `98d8694b…`. The [generated build script](receipts/family-build.sh) and [handler](receipts/family-worker.ts) were preserved. The generated loader calls the guest's `add` after shim initialization. An independent replay of those exact files returned HTTP 200 with body `42` twice in sequence and four times with overlapping requests. `GET /?b=24` returned `43`; the original input returned `42` again. Every tested HTTP port refused connections after cleanup. [Family HTTP receipt](receipts/family-http.json) · [Shutdown receipt](receipts/shutdown.json)

The [guide routing follow-up](guide-routing/README.md) records the design and security nearby reruns with all 11 candidates and the installed umbrella enabled.
