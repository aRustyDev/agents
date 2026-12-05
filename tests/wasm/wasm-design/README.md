# Wasm design QA

The [candidate](../../../content/skills/wasm-design/SKILL.md) handles new or revised Wasm ABI and WIT contracts. The runnable handoff uses [Worker boundary v1](fixtures/boundary-v1.md) and its [success and rejection vectors](fixtures/vectors-v1.json). Discovery inputs and the exact prompts are in the [fixture recipe](discovery-fixtures.md) and [case manifest](case.json).

## Skill validation and corpus

| Check | Exit | Result |
| --- | ---: | --- |
| `/usr/bin/python3 ~/.codex/skills/.system/skill-creator/scripts/quick_validate.py wasm/skills/wasm-design` | 0 | Frontmatter and skill name passed. [Validator log](receipts/skill-creator.log) |
| Resolve all five entry links from the staged project path | 0 | The three guides resolve to the canonical OKF v0.3 root and the two examples resolve to the shared example tree. [Resolved paths and hashes](receipts/staged-links.log) |
| `/usr/bin/python3 "$scratch/validate-v03.py" "$refs" --json` | 0 | The official OKF validator pinned to `527e81aff55992be21507e97004286789126f88c` reported zero errors and warnings. [Validator log](receipts/okf-v03.log) |
| OpenLore graph, stats, and orphans using the pinned `lore_okf` and the canonical bundle at `/docs/refs` | 0 | One bundle, 270 concepts, 69 explicit concept pairs, and all three guides present. Graph tools and output were in scratch. [Tool fingerprint](receipts/lore-okf-fingerprint.json) · [Graph statistics](receipts/stats.json) |
| `qmd --index wasm-design collection add "$refs" --name references` and `qmd --index wasm-design get qmd://references/<guide>` | 0 | QMD 2.9.0 indexed 276 Markdown files from the same root and retrieved the three linked guides. Index and configuration were in scratch. This run covered lexical indexing and exact retrieval. [QMD log](receipts/qmd.log) |

The OpenLore commands were `"$LORE_OKF_PYTHON" -m lore_okf --config "$workspace/wasm-engineering/lore.json" --source-root "$workspace/wasm-engineering" <graph|stats|orphans> --bundle /docs/refs`, run through the shared `graph()` wrapper with scratch output. See [corpus maintainer notes](corpus-notes.md) for proposed verification updates.

## Core Worker ABI check

The run reused the installed sources and test runner by hash. The read-only source was `/Users/asmith/.agents/skills/wasm-engineering`. Scratch dependencies came from copies of the workspace installs with matching lockfiles. All new execution was on macOS 27.3 arm64. The first build with Homebrew's Rust 1.100.1 and upstream target std exited 101 with `E0514`. Building with upstream Rust 1.100.1, LLVM 23.1.5, and the matching wasm32 std succeeded using Homebrew Cargo 1.100.1. [Extracted source manifest](receipts/source-inputs.sha256) · [Upstream Rust checksums](receipts/rust-distributions.sha256)

| Command from the named scratch directory | Exit | Observed result |
| --- | ---: | --- |
| `cargo build --locked --offline --release --target wasm32-unknown-unknown` from `$native/examples/worker-abi` | 0 | Import-free Rust core guest, SHA-256 `5901c7347e2c222ef2a322655437f40fd82b0821191a02b659e88f0a4776b1d4`. |
| `wasm-tools validate target/wasm32-unknown-unknown/release/worker_abi.wasm` and `wasm-tools print target/wasm32-unknown-unknown/release/worker_abi.wasm` | 0 | wasm-tools 1.264.0 confirmed the core module with memory plus the four declared functions. |
| `python3 tools/worker_scenarios.py worker-abi "$scratch/receipts"` from `$native` | 0 | `café 東京` was 12 bytes and returned `CAFé 東京`. Mode 1 grew memory by 65,536 bytes. Overlapping requests returned `ALPHA` and `BETA` with overlap observed in one isolate. Guest rejection returned 422 and output decoder failure returned 500. Each response reported zero live allocations. [Runtime receipt](receipts/worker-abi.json) |

The core suite used Node 26.14.0, Wrangler 4.170.0, and local workerd 1.20261129.1 with compatibility date `2026-12-01` and no explicit flags. The runner launches Wrangler on a private loopback port and uses no external Worker deployment.

## WIT composition check

`python3 tools/secondary_hosts.py component-compose "$scratch/receipts"` from `$native` exited 0. The tools were wasm-tools 1.264.0, WAC 0.12.0, Wasmtime 51.0.0, jco 1.43.0, and Node 26.14.0 on Darwin arm64. The wasm32 WAT inputs were wrapped with `wasm-tools component embed` and `component new`. The WIT package is `example:math@0.1.0`. The provider world exports `arithmetic` and the consumer world imports it. The composed component has no imports and exports `answer: func(input: s32) -> s32`. `wasmtime run -C cache=n --invoke 'answer(20)' composed.wasm` and the Node fixture against jco's transpiled ESM and core Wasm sidecars both returned `42`. [Component receipt and binary hash](receipts/component-compose.json) · [Recovered provider](receipts/provider.wit) · [Recovered consumer](receipts/consumer.wit)

Replacing the provider in `wac plug consumer.wasm --plug wrong-provider.wasm -o rejected.wasm` exited 1 with `no matching imports`. The package and interface names matched, while `double` took and returned `s64` in the replacement and `s32` in the consumer import. The executed component lane covers the scalar signature and the two named hosts. [Recovered incompatible provider](receipts/wrong-provider.wit)

## Native Wasm handoff

`python3 "$qa/consume_boundary.py" "$native" "$scratch/receipts/consumer.json"` exited 0. The consumer submitted the versioned raw vectors over HTTP. The 12-byte positive vector returned 200 with a one-page growth and the expected text. The single byte `ff` returned 422 with `guest_rejected_input`. Both had zero outstanding allocations. The Rust guest allocates in its linear memory. The Worker instantiates one guest per accepted request and invokes guest release for both allocations on success and only the input on rejection. [Contract](fixtures/boundary-v1.md) · [Inputs](fixtures/vectors-v1.json) · [Consumer observations and identities](receipts/consumer.json)

## Published Indexer regression and manifest

The snapshot is commit `929d4dd61a2fa7e9dd2526b3ef429e779cf20553`. The first sandboxed download exited 6 on DNS. The authorized download, extraction, manifest hash, all 50 file hashes, and comparison with the verified `wasm-reference` fixtures exited 0. The harness was staged after checksum verification. [Acquisition commands and exits](receipts/indexer-acquisition.log) · [Published file hashes](receipts/verified-files.log) · [Shared fixture parity](receipts/shared-files.log)

| Command | Exit | Result |
| --- | ---: | --- |
| `(cd "$stage/tests/indexer" && UV_OFFLINE=1 uv run regression.py check "$v1")` | 1 | The scratch cache lacked pinned Playwright 1.58.0. [Initial diagnostic](receipts/regression.log) |
| `(cd "$stage/tests/indexer" && uv run regression.py check "$v1")` | 0 | Installed Playwright 1.58.0 and used its matching Chromium headless shell. Both Healthy and Ready edits passed at 1440 px and 420 px. Both writer paths, broker settlement, and byte-identical second builds passed. [Regression log](receipts/regression-retry.log) |
| `python3 "$micro/shared/validate_bundle.py" "$v1"` | 0 | Native v1 seam manifest passed. [Manifest log](receipts/manifest.log) |

Fixture paths came from the verified `fixtures.json` under the scratch snapshot, with uv 0.13.12 and all test caches in scratch. The regression log covers the original assertions without modifications.

## Original Indexer handoffs

```sh
python3 "$micro/skills/microservice-architecture/tests/check_handoffs.py" \
  --seams "$v1" --legacy "$legacy" --evaluate "$evaluate" --refactor "$refactor" \
  --current-state "$current" --greenfield "$greenfield" --requirements "$requirements" \
  --sparse-evaluate "$sparse" --plan "$plan"
python3 "$micro/skills/microservice-planning/tests/check_handoff.py" "$plan" "$refactor/index.md"
```

- Architecture exited 0 on v1 and legacy inputs, the requirements-only case, insufficient independent deployment evidence, and refactor-to-plan links. [Architecture log](receipts/architecture.log)
- Planning exited 0 with 29 tasks, 12 gates, and 81 local links verified against the refactor input. [Planning log](receipts/planning.log)

## v1 handoff using the actual Wasm result

The [evaluation](format-adapter/evaluation/index.md) manifests the executed native consumer receipt. The [plan](format-adapter/plan/index.md) links one task to the evaluation finding and another to the verified Indexer service record as a separate input. The Wasm evidence concerns a synthetic fixture within the `app-document-search` test envelope.

| Command | Exit | Result |
| --- | ---: | --- |
| `python3 "$qa/make_adapter.py" "$v1" "$scratch/format" "$qa/receipts/consumer.json"` | 0 | Generated the two bundles against the pinned scratch snapshot. |
| `python3 "$micro/shared/validate_bundle.py" "$role_evaluation"` | 0 | [Evaluation validator](receipts/role-evaluation.log) |
| `python3 "$micro/shared/validate_bundle.py" "$role_plan"` | 0 | [Plan validator](receipts/role-plan.log) |
| `python3 "$micro/skills/microservice-planning/tests/check_handoff.py" "$role_plan" "$role_evaluation/index.md" "$v1/index.md"` | 0 | Two tasks reached two source records. [Handoff log](receipts/role-handoff.log) |
| Same planning command on a fresh relocated copy with only the target finding anchor renamed | 1, expected | The checker identified the missing `finding-wasm-buffer-lifecycle` target. [Rejection log](receipts/role-negative.log) |

The retained QA adapter points to the checksum-matching shared snapshot using relative paths. Its additional planning check exited 0. [QA handoff log](receipts/role-qa-handoff.log)

## Actual Codex selection

The probes used fresh ephemeral chats with Codex CLI 0.173.0, GPT-6.2 Sol, and the installed `wasm-engineering` umbrella enabled. The recipe and exact CLI invocations are recorded in the linked receipts. Skill-file reads and successful runtime test events establish the observed routes.

| Probe | Exit | Thread and observed result |
| --- | ---: | --- |
| Positive with all siblings | 0 | `01a2439c-b2b0-7451-a4ef-76cf6234de60` opened the staged `wasm-design/SKILL.md`, the ABI and memory lifecycle guide, and the Worker ABI guide. In local workerd, two requests overlapped while one grew memory by 64 KiB and detached its old view. Both returned the expected bytes with zero live allocations. [Rerun receipt](receipts/discovery-positive-full-family.json) |
| Nearby with all siblings | 0 | `01a243a3-f3bf-7e20-bc7d-de6c8530b9b0` opened the staged `wasm-integration/SKILL.md`, the Workers buffer ABI guide, the buffer fixture README, and the installed Wrangler skill. The chat passed both supplied vectors through a workerd service binding. An independent loopback HTTP replay returned 200 for the growth vector, 422 for malformed UTF-8, and 200 with `WORKERD` for a changed input. Each response reported zero live allocations. The guest and loader hashes matched the raw inputs. [Rerun receipt](receipts/discovery-nearby-full-family.json) |
| Initial positive | 0 | `01a24375-d406-7b91-b559-ba411b5a9769` opened the staged `wasm-design/SKILL.md`, the ABI and memory lifecycle guide, and the Worker ABI guide. It produced a separate in-place buffer design and exercised growth, overlapping calls, invalid UTF-8, and an injected allocation failure in local workerd. [Trace](receipts/discovery-positive.json) · [Actual contract](receipts/discovery-positive-contract.md) |
| Initial nearby | 0 | `01a24377-8583-7f83-a20e-8387af787474` opened the staged `wasm-integration/SKILL.md` and the Wrangler and Workers development skills. The resulting handler used the supplied loader and unchanged guest. Both supplied vectors passed, along with caller cleanup and overlap checks. [Trace](receipts/discovery-nearby.json) · [Actual Worker](receipts/discovery-nearby-worker.ts) |

Both reruns verified all 11 workspace candidates, including `wasm-integration` and `wasm-testing`, alongside the installed umbrella. For the positive rerun, the linked integration entry was updated before inventory and launch. During the nearby rerun, a separate edit added D1 guidance. The successful read event matches the launch fingerprint, and the receipt records the subsequent fingerprint. The initial positive project was staged before `wasm-integration` appeared. The initial nearby project included it. [Initial probe inventories](receipts/discoverable-skills.json)

The chat probes used a workerd service binding. The separate native handoff test exercised real loopback requests. The initial positive chat's in-place contract and the native handoff's two-buffer contract use distinct ABIs. The scalar WIT fixture leaves component resource lifetimes unexercised. These runs cover only the stated local hosts and settings.

## Source integrity

The installed umbrella, original workspace skill tree, and canonical corpus matched their before-and-after file fingerprints. Separate comparisons of symlink target listings also passed. The maintained corpus and example sources retained their existing identities and verification history. [Source fingerprints](receipts/source-integrity.log)
