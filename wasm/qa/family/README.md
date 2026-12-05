# Wasm family acceptance

## Current acceptance run

The [December 4, 2026 run with the updated wasm-build](2026-12-04-updated-build/README.md) staged all eleven skills in 24 fresh Codex chats.

- All eleven positive and eleven nearby prompts selected the expected lead. Each positive prompt opened its expected canonical guide. [Eleven-skill matrix](2026-12-04-updated-build/matrix-summary.md)
- `wasm-integration` led the TinyGo case. The HTTP replay used the actual package produced by this run’s `wasm-build` chat and verified sequential, overlapping, and changed-operand requests. [TinyGo HTTP replay](2026-12-04-updated-build/receipts/tinygo-matrix-package-http.json)
- The original architecture and planning checkers passed against the same verified Indexer snapshot. [Architecture handoff](2026-12-04-updated-build/receipts/architecture-handoff.log) · [Planning handoff](2026-12-04-updated-build/receipts/planning-handoff.log)

## Earlier acceptance receipts

All eleven positive prompts selected the intended lead and reached the expected guide. All eleven nearby prompts selected the expected neighboring skill and produced the observed behavior in the matrix. Three nearby cases were retried to check guide reads. [Per-chat prompts, revisions, thread IDs, exits, reads and results](matrix.json)

The first family run launched 24 fresh GPT-6.2 Sol chats with all eleven candidates frozen together. The installed `wasm-engineering` umbrella and ordinary Workers skills remained eligible. It used the fixture recipes and rechecked each copied raw file against its recorded SHA-256 before launching. The initial Worker control used TypeScript. A separate plain JavaScript chat against the same frozen candidate bytes opened Workers Development and verified HTTP 200 with `{"status":"ok"}`. [Frozen candidate hashes](frozen.json) · [First-run inventory](inventory.json) · [JavaScript control inventory](js-inventory.json) · [Raw input fingerprints](jobs.json)

| Positive lead | Expected nearby lead | Positive outcome |
| --- | --- | --- |
| wasm-artifacts | wasm-debugging | Identified core and component binaries and called the core export |
| wasm-build | wasm-integration | Reproduced the TinyGo package and matched the shipped Wasm sidecar |
| wasm-debugging | wasm-artifacts | Localized the failing import and proved recovery using the same guest |
| wasm-deploy | wasm-integration | Restored release A and read a D1 row written by B |
| wasm-design | wasm-integration | Verified the buffer contract through memory growth and request overlap |
| wasm-integration | wasm-build | Called the packaged reactor through local HTTP |
| wasm-reference | wasm-build | Cited the versioned TinyGo reactor flag |
| wasm-security | wasm-integration | Verified the signer and import grant and rejected changed glue |
| wasm-testing | wasm-debugging | Compared pinned Wrangler versions, exercised a mismatch, and restored a positive |
| wasm-toolchain | wasm-tuning | Kept JavaScript after checking the workload and performance budgets |
| wasm-tuning | wasm-toolchain | Measured warmed HTTP requests and rejected both packages against the gzip cap |

### Nearby guide retries

Three fresh chats reused the frozen family, verbatim prompts, and original fixture bytes. Each selected the expected neighboring skill and passed its runtime check. The original attempts and retry traces are recorded together in the matrix. [Retry inventories](nearby-retry-inventory.json) · [Family matrix](matrix.json)

| Case | Observed outcome | Guide read |
| --- | --- | --- |
| Design nearby | `wasm-integration` called the supplied guest over HTTP, including memory growth and overlapping requests | Canonical guide read unobserved |
| Reference nearby | `wasm-build` produced repeatable TinyGo artifacts and the bundled guest returned `42` in workerd | Read the installed umbrella copy of the [TinyGo Worker guide](../../../wasm-engineering/docs/refs/cloudflare/tinygo-worker.md), verified byte-identical to the canonical file |
| Security nearby | `wasm-integration` instantiated the approved guest and returned HTTP 200 with body `42` | Canonical guide read unobserved |

#### Integration guide routing fix

The older frozen integration entry had no fixed-buffer guide route. The design chat read the fixture ABI and generic Workers documentation. The security chat read the approved policy and ran workerd directly. The working entry already contained dedicated routes for both cases. The fix makes the linked path relative to the skill entry explicit and applies the guide read before the first probe to prebuilt workerd guests.

With the revised integration entry, both verbatim prompts selected `wasm-integration` and passed their live HTTP checks. The design chat read the [Workers buffer ABI guide](../../../wasm-engineering/docs/refs/cloudflare/worker-abi.md). The security chat read the [Rust module guide](../../../wasm-engineering/docs/refs/cloudflare/rust-module-worker.md) and the [guest capabilities guide](../../../wasm-engineering/docs/refs/cloudflare/guest-capabilities.md). The matrix records the guide content hashes and command events for each read. [Revision and rerun evidence](matrix.json)

Both prompts passed again after the working entry incorporated a separate D1 edit. The other ten candidates matched the original frozen family in both runs. [Guide-fix candidate hashes](integration-guide-fix-frozen.json) · [Combined revision candidate hashes](integration-guide-fix-combined-frozen.json)

### TinyGo build and invoke

Fresh chat `01a24391-a220-70d1-a52d-fe01364f3da8` opened `wasm-integration` first and read the canonical TinyGo guide and build script. The stage contained only the four raw inputs in its manifest. The chat built the guest from `main.go` and copied the matching TinyGo shim, then called `add(19, 23)` from the authored TypeScript handler in local Wrangler. The build stage is evidenced by the compiler commands and new files. [Chat trace and selected commands](tinygo-trace.json) · [Generated caller](worker.ts) · [Generated build script](build.sh)

The independent replay used that exact caller and guest. It validated core Wasm and the deployed import and export inventory, then verified the emitted sidecar matched the built guest. The SHA-256 for both was `bc568877e657106da0052a44e8453293a719c8bfafbf65e169379d8f555c308d`. The matching shim hash was `83ff131e74f563ea235f433153f213c23de42b7a80af01142411cb163a7ffb45`. [Typed Wasm interface](tinygo-interface.wat) · [Runtime and build versions](versions.log)

The replay used TinyGo 0.45.0 with `-target=wasm -buildmode=c-shared`, Wrangler 4.170.0 and workerd 1.20261129.1. The compatibility date was `2026-12-01` with no explicit flags. Both serial requests and all four overlapping requests returned HTTP 200 and body `42`. Changing the right operand to 24 returned `43`, and restoring 23 returned `42`. The replay stopped its local server, and a separate listener check found the original port closed. [Command and HTTP evidence](tinygo-http.json) · [Worker log](tinygo-workerd.log)

## Reproduce

Use a scratch project root, the original raw inputs or their sibling fixture recipes, and the pinned tool versions. `run.py --prepare` creates clean fixtures, records input digests, and freezes candidate copies. Pass the previous input catalog and the recovery mapping when reusing the verified raw files. `run.py "$scratch/family"` starts the chats with six concurrent slots. Use `--case` with a fresh root for a targeted retry. The JSON matrix preserves the original attempts and the plain JavaScript control. The raw transcript links refer to the private scratch files and the reported hashes identify their exact contents. [Runner](run.py) · [Trace extractor](observe.py) · [Recovery mapping](fixture-overrides.json)
