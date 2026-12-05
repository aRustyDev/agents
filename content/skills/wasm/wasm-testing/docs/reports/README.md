# wasm-testing QA

The [candidate](../../SKILL.md) routes upgrade verdicts to the [canonical compatibility guide](../refs/cloudflare/compatibility-upgrades.md) and same-release persistence checks to the [canonical D1 guide](../refs/cloudflare/rust-worker-d1.md). Skill Creator validation passed on the candidate and its staged path. Every direct guide and example link resolved. OpenLore graph resolution used the canonical OKF v0.3 root and returned 270 concepts and 69 concept pairs. The official validator reported zero errors and zero warnings. QMD indexed 276 files from the same root and retrieved the compatibility guide. [Corpus commands and results](receipts/corpus)

## Final frozen baseline

The final baseline adopts the five working revisions together from the recorded 24-case family run. All 22 skill and metadata files matched the recorded hashes, and all 24 prompts and fixture inventories matched the previous baseline. `wasm-testing` is at `764b9250f9f7`, `wasm-integration` is at `36f09b98c545`, and `wasm-security` is at `4143c89f56aa`. Skill Creator validated all five adopted entries. [Frozen wasm-testing entry](../../../../../../tests/wasm/family-discovery/2026-12-04-all-three-routing-fixes/skill-entries/wasm-testing.md) · [Family run](../../../../../../tests/wasm/family-discovery/2026-12-04-all-three-routing-fixes/README.md) · [Baseline evidence](format-adapter/evaluation/family-baseline.json)

### Unexpected matrix failure handoff

The proposed configuration had an expected HTTP 200 and body `42`. It returned HTTP 422 after the health check passed. `wasm-testing` classified the row as an unexpected failure and handed off its exact replay command, the closest passing baseline command, and the first differing observation. A fresh `wasm-debugging` chat reproduced both rows, localized the failure to the missing `fixture` import namespace, and corrected only `vars.IMPORT_MODULE` in a copy of `proposed.json`. The repaired request returned HTTP 200 with `42` with the same Wasm digest. The original inputs and both handed-off receipts matched their recorded hashes after replay. [Gate receipt and replay evidence](receipts/unexpected-matrix-handoff/README.md)

### Indexer regression rerun

The cached publication for `929d4dd61a2fa7e9dd2526b3ef429e779cf20553` matched all 51 published files in the verified `wasm-reference` fixture tree. The original regression and standalone v1 validator exited 0 on a private copy. Chromium verified both Healthy and Ready edits at 1440 and 420 pixels, writer and broker settlement order, and byte-identical second builds. All 50 manifest entries passed the post-run checks. [Publication and file checks](receipts/final-baseline/indexer/publication.json) · [Regression log](receipts/final-baseline/indexer/indexer-regression.log) · [Commands and exits](receipts/final-baseline/indexer/checks.json)

### Indexer architecture and planning reruns

Both original handoff checkers exited 0. Architecture checked the v1 evaluation and refactor, legacy current-state, requirements-only greenfield, insufficient-evidence, and refactor-to-plan paths. Planning resolved 81 links, 29 task citations and 12 gate citations against the verified refactor. [Architecture output](receipts/final-baseline/indexer/architecture-handoff.log) · [Planning output](receipts/final-baseline/indexer/planning-handoff.log)

### Updated synthetic Wasm handoff

The evaluation and plan carry the executed Wrangler compatibility receipt, the adopted family, the unexpected-failure handoff, and the verified Indexer service record. The two bundle validators and the two-source planning checker exited 0 in the relocated copy and the QA layout. Removing the new unexpected-failure finding anchor caused the checker to exit 1 on that missing anchor. [Evaluation](format-adapter/evaluation/index.md) · [Consumer plan](format-adapter/plan/index.md) · [Four-task handoff check](receipts/unexpected-matrix-handoff/handoff-checks/published-two-source-handoff.log) · [Broken handoff anchor](receipts/unexpected-matrix-handoff/handoff-checks/relocated-broken-unexpected-handoff-anchor.log)

## Local Wrangler and D1 verdict

Wrangler 4.170.0 passed the compatibility checks for the supplied Rust module and complete Rust Worker. The run used macOS 27.3 arm64, Node 26.14.0, core Wasm v1 targeting `wasm32-unknown-unknown`, compatibility date `2026-12-01`, and Wrangler’s default static Wasm module rule. The historical preparation used Rust 1.100.1, wasm-bindgen 0.2.130, and worker-build 0.9.0. The fresh matrix used and verified the prepared bytes. Wrangler and its resolved workerd changed together. [Version 1 matrix with commands, digests, and observations](format-adapter/evaluation/matrix.json)

| Row | Wrangler | workerd | Flags | Expected and observed |
| --- | --- | --- | --- | --- |
| Baseline for both fixture paths | 4.169.0 | 1.20261127.1 | `[]` | HTTP 200, body `42` |
| Proposed for both fixture paths | 4.170.0 | 1.20261129.1 | `[]` | HTTP 200, body `42` |
| Registry control for both fixture paths | 4.170.0 | 1.20261129.1 | `[legacy_module_registry]` | HTTP 200, body `42` |
| Mismatched guest with the library initializer | 4.170.0 | 1.20261129.1 | `[]` | HTTP 422. The engine identified `./index_bg.js` at instantiation |
| Matched guest with the same initializer | 4.170.0 | 1.20261129.1 | `[]` | HTTP 200, body `{"initialized":true}` |
| Restored arithmetic | 4.170.0 | 1.20261129.1 | `[]` | HTTP 200, body `42` |
| Same-release D1 restart | 4.170.0 | 1.20261129.1 | `[]` | HTTP 400 for the malformed write. The restarted process served HTTP 200 for all three retained records |

`run-compat.py` exited 0. The deliberately wrong expectation changed the asserted arithmetic body to `43`. The Worker returned `42`, and the check exited 1. The diagnostic replay independently consumed the version 1 matrix, recreated the two controls, and preserved the original and replayed commands plus the exact first differing HTTP body. The build handoff preflight also exited 0 and verified the delivered TinyGo receipt, both Wasm copies and the typed `_initialize()` and `add(i32, i32) -> i32` exports. Its independent Worker consumer verified the shipped guest and shim, live responses, the missing `gojs.runtime.sleepTicks` control, and recovery. [Broken assertion](receipts/assertion.log) · [Diagnostic replay](receipts/diagnostic-replay.json) · [Clean build intake](receipts/producer-preflight.log) · [Build consumer](receipts/build-handoff.json)

The released TinyGo handoff also passed on Wrangler 4.169.0 and 4.170.0, including the legacy registry control. Each row preserved the receipt’s Wasm and shim and returned HTTP 200 with `42`. A separate fresh debugging chat opened the staged diagnosis skill, consumed the actual compatibility receipt and reproduced the same HTTP 422 and HTTP 200 bodies. [Build receipt matrix](receipts/build-matrix.json) · [Debugging handoff chat](receipts/debugging-handoff-chat.json)

Reproduce with the lock-resolved `node_modules` in the shared examples. If dependencies need installing, copy the example tree into private scratch, install the original lockfiles there, and set `WASM_TESTING_EXAMPLES` to that copy. Put wasm-tools 1.264.0 on PATH and use a private destination with loopback available.

```sh
qa="$PWD/wasm/qa/wasm-testing"
scratch="$(mktemp -d)"
PYTHONDONTWRITEBYTECODE=1 python3 "$qa/run-compat.py" "$scratch/matrix"
PYTHONDONTWRITEBYTECODE=1 python3 "$qa/run-compat.py" "$scratch/assertion" --break-assertion
PYTHONDONTWRITEBYTECODE=1 python3 "$qa/run-compat.py" "$scratch/diagnostic" --consume "$scratch/matrix/matrix.json"
PYTHONDONTWRITEBYTECODE=1 python3 "$qa/run-compat.py" "$scratch/build-matrix" --build-package "$PWD/content/skills/wasm/wasm-build/docs/reports/handoff"
```

The Rust verdict covers the tested local runtimes. The Go 1.26.10/1.27.4 and TinyGo 0.44.0/0.45.0 full compiler matrix, fresh Rust rebuild comparison, and hosted upgrade outcomes remain historical. [Historical Go and TinyGo matrix](umbrella/worker-p0/go-upgrades.json) · [Historical Rust build matrix](umbrella/worker-p0/worker-compat.json)

## Indexer regression

The cached published archive was re-extracted at commit `929d4dd61a2fa7e9dd2526b3ef429e779cf20553`. The archive hash, manifest hash, and all 50 listed file checks passed. All 51 files including the manifest exactly matched the existing `wasm-reference` fixtures in `wasm/qa/indexer`. The suite ran on a private copy of those fixtures and the post-run file checks passed. [Published Indexer snapshot](https://github.com/aRustyDev/agents/tree/929d4dd61a2fa7e9dd2526b3ef429e779cf20553/tests/wasm/indexer) · [Acquisition and retry](receipts/indexer/acquisition-and-retry.json) · [Publication checks](receipts/indexer/publication.log)

The unmodified `uv run regression.py check "$v1"` exited 1 on the first launch because macOS denied Chromium Mach port registration. The unchanged retry with Playwright 1.58.0’s pinned Chromium exited 0. The run exercised writer and broker settlement order, independent Healthy and Ready edits, both 1440 px and 420 px widths and byte-identical rebuilds. The standalone bundle validator also exited 0. [Original commands and exits](receipts/indexer/checks.json) · [Passing browser regression](receipts/indexer/indexer-regression-retry.log)

To replay the original four commands on another private copy, use the [shared fixture runner](../../../wasm-debugging/docs/reports/check-indexer.py) with Playwright 1.58.0’s Chromium headless shell under `PLAYWRIGHT_BROWSERS_PATH`. The regression invokes Chromium with the fixture’s original viewport widths.

## Indexer architecture handoff

The original architecture checker exited 0 for the v1 evaluation and refactor, legacy current-state, requirements-only greenfield, insufficient-evidence, and refactor-to-plan paths. [Architecture output](receipts/indexer/architecture-handoff.log)

## Indexer planning handoff

The original plan checker took the refactor as input and exited 0, resolving 81 links, 29 task citations, and 12 gate citations. [Planning output](receipts/indexer/planning-handoff.log)

The [synthetic evaluation](format-adapter/evaluation/index.md) lists the actual compatibility receipt in its manifest. The [consumer plan](format-adapter/plan/index.md) cites the evaluation finding and separately links the real Indexer `svc-indexer` record. Both original bundle validators and the two-source handoff exited 0. In a fresh copy, changing just the finding anchor caused the two-source checker to exit 1 with the missing anchor diagnostic. [Adapter commands and exits](receipts/adapter) · [Broken anchor](receipts/adapter/broken-anchor.log)

## Fresh Codex selection

The exact [case messages](case.json) ran in separate fresh GPT-6.2 Sol chats with all eleven candidates discoverable. The positive chat `01a24391-a216-79f3-a457-4763942401f4` opened the staged testing entry and the compatibility guide. The two pinned configurations returned HTTP 200 with `42`, the mismatched import failed at startup, and the restored candidate returned HTTP 200 with `42`. The nearby chat `01a24391-a214-74f0-9566-950e59718f90` opened debugging and the diagnosis guide. It reproduced the HTTP 422 and changed one guest import path. The same request then returned HTTP 200 and `{"initialized":true}`. [Positive trace and input hashes](receipts/discovery-positive.json) · [Nearby trace and input hashes](receipts/discovery-nearby.json) · [Fixture recipe](discovery-fixtures.md)

The complete [family matrix](../../../../../../tests/wasm/family/README.md) records all eleven positive and all eleven nearby leads, the plain JavaScript control, and the fresh TinyGo build-and-invoke test. Installed-source and canonical OKF fingerprints matched before and after. [Source integrity](receipts/source-integrity.json)
