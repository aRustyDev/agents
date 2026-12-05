# Eleven-candidate acceptance with the updated wasm-build

This run staged all eleven candidates in 24 fresh Codex projects. The updated `wasm-build` entry matched the revision that closed the TinyGo guide-read gap in the ten-candidate follow-up. The current `wasm-integration` entry includes the D1 restart and guide-selection additions in the workspace. The other nine candidate entries and their packaged files matched the first eleven-candidate freeze. The original installed umbrella and ordinary Workers skills were eligible. [Revision comparison](receipts/freeze-check.json) · [Frozen inventory](receipts/frozen.json) · [App skill inventory](receipts/inventory.json) · [Exact prompts and inputs](receipts/jobs.json)

## Discovery matrix

All 11 positive and 11 nearby prompts selected their expected lead and produced the expected results. All 11 positive prompts opened their expected canonical guide. The plain JavaScript control selected Workers Best Practices and returned HTTP 200 with `{"status":"ok"}` through local Wrangler. Each of the 24 cases exited 0. [Per-role results](matrix-summary.md) · [Fresh chat evidence](receipts/observations.json) · [Process results](receipts/matrix-process.log)

## TinyGo build and invoke

Fresh chat `01a243a4-34ee-7e71-b71b-35c11e7e142d` opened `wasm-integration` first, then opened its canonical TinyGo guide. The project started with the arithmetic Go source, Wrangler configuration, package manifest and lockfile. The chat built the reactor from source, paired it with the release shim, and made a real request to local Wrangler over loopback. The Worker returned HTTP 200 and body `42`. [Observed command trace](receipts/tinygo-trace.json) · [Generated build script](receipts/build.sh) · [Generated loader](receipts/worker.ts)

Independent consumers ran the exact generated loader with the fresh reactor and the actual package from the updated `wasm-build` guide-read run. Preflight verified the transferred archive, all 14 member digests, the guest, the release-matched shim and the bundled sidecar. Both replays matched each guest's Wrangler sidecar bytes and matched the inlined shim to the standalone shim. The loader calls the guest's `add` after `go.run` and creates a fresh instance on each request. [Updated producer receipt](../../../../content/skills/wasm/wasm-build/docs/reports/receipts/acceptance-guide-read.json) · [Producer preflight](receipts/updated-producer-preflight.log) · [Fresh guest HTTP receipt](receipts/tinygo-fresh-http.json) · [Transferred guest HTTP receipt](receipts/tinygo-updated-package-http.json)

For each pair, two sequential requests and four overlapping requests returned HTTP 200 and `42`. A disposable copy of the caller using `19 + 24` returned `43`, then the restored caller returned `42`. The fresh guest and its sidecar share SHA-256 `eb6d667332249f04e4944aa5cb6083b8bd2f80403cc863edc84ff661ed32c332`. The transferred guest and sidecar share SHA-256 `98d8694b195df29a1c8c7ce6e0da42ca776b17ee20a107b7d62b885f8dc1b1d0`.

The matrix's fresh `wasm-build` positive chat opened all 4,544 bytes of the canonical TinyGo guide and produced another archive. The verifier checked its 15 manifest entries and compared the actual bundled Wasm to its input. A third consumer transferred that specific package and ran the same loader and HTTP checks. The package's guest and shim match the earlier updated package. [Fresh build and guide-read receipt](receipts/matrix-producer.json) · [Fresh package HTTP receipt](receipts/tinygo-matrix-package-http.json)

All 13 TinyGo test listeners refused connections after shutdown. [Shutdown receipt](receipts/tinygo-shutdown.json)

## Indexer regression

The same verified `wasm-reference` Indexer fixtures were copied into scratch. The pinned publication archive for `929d4dd61a2fa7e9dd2526b3ef429e779cf20553` was re-extracted and its archive digest rechecked. The publication and shared copy passed both the manifest check and all 50 listed file checks, with 51 identical files including the manifest. The original regression checked the Healthy and Ready changes at 1440 and 420 pixels and exited 0. The v1 bundle validator also exited 0. [Snapshot verification](receipts/indexer-snapshot.log) · [Chromium regression](receipts/indexer-regression.log) · [Bundle validator](receipts/indexer-manifest.log) · [Post-run hashes](receipts/indexer-after.log)

## Indexer architecture handoff

The original architecture checker exited 0 using the same nine named fixtures. [Architecture handoff](receipts/architecture-handoff.log)

## Indexer planning handoff

The original planning checker exited 0 with the verified refactor index as its input. The synthetic evaluation and plan also validated and resolved the updated Wasm receipt and the real Indexer service record as two separate sources. The relocated broken anchor returned exit 1 as expected. [Planning handoff](receipts/planning-handoff.log) · [Synthetic handoff](receipts/role-handoff.log) · [Broken-anchor control](receipts/role-broken-anchor.log)

## Runtime and reproduction

The runner used Codex CLI 0.173.0 with GPT-6.2 Sol, pinned fixtures, and isolated temporary projects. HTTP replays used Wrangler 4.170.0 and workerd 1.20261129.1 on loopback, compatibility date `2026-12-01` and empty explicit flags. The TinyGo release was 0.45.0. [Tool versions](receipts/tool-versions.log)

The suite used the existing [family runner](../run.py) and [trace extractor](../observe.py). The [frozen job manifest](receipts/jobs.json) records source paths, exact prompts and raw-file hashes. The Indexer replay used [run-indexer.sh](../../../../content/skills/wasm/wasm-integration/docs/reports/run-indexer.sh).

The canonical OKF corpus and installed and workspace umbrella fingerprints matched before and after the run. [Source integrity](receipts/source-integrity.json)
