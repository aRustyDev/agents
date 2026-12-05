# Ten-candidate Wasm acceptance

The acceptance scope was the ten available candidates. Each matrix case used a new disposable Codex project with the same frozen set of ten Wasm candidates and the installed `wasm-engineering` umbrella. The runner compared both enabled names and actual entry paths across the complete matrix. [Matrix results](matrix-summary.md) · [Frozen skill revisions](receipts/frozen-inventory-retry.json) · [Enabled inventory](receipts/matrix-visible.json) · [Prompts and fixture digests](receipts/matrix-inputs.json)

## TinyGo build-and-invoke

The original probe opened `wasm-build` before `wasm-integration` and reached HTTP 200 with `42`. It missed the lead-selection criterion. The integration description now puts the host call and live result first, including when the guest needs a build. Skill Creator validation passed. The fresh retry opened the staged `wasm-integration/SKILL.md` first, followed by `wasm-build/SKILL.md` in the same read, and opened the integration TinyGo Worker guide. Its thread was `01a24388-0348-7e00-8ff0-1eb2493df2d1`. Both Codex invocations exited 0. [Original frozen revision](receipts/frozen-inventory.json) · [Validator result](receipts/integration-validator.log)

The clean project started with only `main.go`, `wrangler.jsonc`, `package.json` and the pinned lockfile. It compiled TinyGo from source using `-target=wasm -buildmode=c-shared -trimpath`, paired it with the release shim, wired `go.run(instance)` and called `add(19, 23)`. The attempt returned HTTP 200 / `42` through Wrangler on loopback. [Generated build script](receipts/compound-build.sh) · [Generated loader](receipts/compound-worker.ts)

The independent replay copied that exact loader into two fresh consumers. It exercised the fresh reactor and the actual released `wasm-build` package. The producer's version 1 receipt, typed import and export inventory, artifact digests and compiler shim matched. Each consumer's dry-run sidecar was byte-identical to its own input. The inlined shim matched its standalone input. [Producer preflight](receipts/build-preflight.log) · [Producer receipt](receipts/producer-build.json) · [Exact commands and HTTP evidence](receipts/compound-http.json)

| Reactor | SHA-256 | Sequential `GET /` | Overlapping `GET /` | Changed to `19 + 24` | Restored `19 + 23` |
| --- | --- | --- | --- | --- | --- |
| Fresh build | `98d8694b195df29a1c8c7ce6e0da42ca776b17ee20a107b7d62b885f8dc1b1d0` | 2 × HTTP 200 / `42` | 4 × HTTP 200 / `42` | HTTP 200 / `43` | HTTP 200 / `42` |
| Released `wasm-build` package | `6c7ff9edb7963307239648cb15c047f337f530dbc1924b24516018534fdcbee4` | 2 × HTTP 200 / `42` | 4 × HTTP 200 / `42` | HTTP 200 / `43` | HTTP 200 / `42` |

Both runs used the same minimal loader and created a fresh TinyGo runtime and core Wasm instance per request. After changing the right operand in scratch for the control, the replay restored the exact original loader bytes. Local execution used macOS 27.3 arm64, TinyGo 0.45.0, Go 1.27.4, LLVM 22.1.4, Binaryen 133, Node 26.14.0, Wrangler 4.170.0 and workerd 1.20261129.1. Workers compatibility date was `2026-12-01` with no explicit flags. The producer package also passed a separate missing-import control and recovery. [Tool versions](receipts/versions.log) · [Producer HTTP evidence](receipts/producer-http.json)

The matrix's separate `wasm-build` positive chat also produced a new portable package. Its guest and Wrangler sidecar are byte-identical to the integration-led fresh build. The integration-led Worker replayed that actual package in a third consumer and passed the same sequential, overlapping, changed-operand and restoration HTTP checks. All three produced and consumed JavaScript shims have the same SHA-256. [Build artifact comparison](receipts/build-case-artifact-comparison.json) · [Third consumer HTTP evidence](receipts/matrix-build-http.json) · [Shutdown checks](receipts/shutdown.json)

## Indexer regression

The same pinned GitHub archive from publication `929d4dd61a2fa7e9dd2526b3ef429e779cf20553` was re-extracted. Its archived digest matched the prior retrieval receipt. The manifest digest and all 50 listed files passed for the publication and a new copy of the verified `wasm-reference` fixtures. All 51 files including `SHA256SUMS` matched byte for byte. The private fixture also passed a post-run checksum check. [Checksum and command log](receipts/indexer-snapshot.log) · [Post-run hashes](receipts/indexer-after.log)

The unmodified Chromium regression and bundle validator each exited 0. Both Healthy and Ready edits were exercised at 1440 px and 420 px. Writer and acknowledgement-order assertions passed, and the second build after each edit was byte-identical. [Regression](receipts/indexer-regression.log) · [Bundle validator](receipts/indexer-manifest.log)

## Indexer architecture handoff

The original architecture checker exited 0 using the same verified fixtures. [Architecture handoff](receipts/architecture-handoff.log)

## Indexer planning handoff

The original planning checker exited 0 with the refactor as the upstream input. Both synthetic bundles and the two-source planning check exited 0 using fresh HTTP evidence from the released package and the verified upstream Indexer service record. The relocated broken-anchor control exited 1 with the expected missing-anchor diagnostic. [Planning handoff](receipts/planning-handoff.log) · [Synthetic handoff](receipts/role-handoff.log) · [Broken anchor](receipts/role-broken-anchor.log)

The canonical OKF corpus and installed and workspace umbrella fingerprints matched the baseline. [Source fingerprints](receipts/source-integrity.json)
