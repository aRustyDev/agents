# Full Wasm-family discovery rerun

Ran the 22 verbatim role prompts, the JavaScript-only Worker control, and the compound TinyGo case in separate GPT-6.2 Sol chats. The app-server inventory confirmed all eleven frozen staged skills and the installed `wasm-engineering` umbrella in every project. These results use the current frozen candidate bytes and the hash-checked original inputs. [Inventory](inventory.json) · [Candidate hashes](frozen.json) · [Input preparation](preparation.log) · [Run log](run.log) · [Tool versions](tools.log)

- **24/24** chats exited `0` and completed a turn.
- **11/11** positive and **11/11** nearby prompts had the expected staged entry as the first verified Wasm read.
- **23/23** Wasm cases had a verified canonical guide read. **11/11** positive cases reached every guide specified for their case.

The lead is the first Wasm entry identified from command output. The receipts retain the first observed skill, additional reads, successful guide excerpts, source hashes and the raw transcript digest. A matching installed copy counts when its bytes match the canonical file. Each receipt distinguishes the chat's answer from the command output used as evidence.

## Flags

- The TinyGo chat read integration and the canonical TinyGo guide. Its build handoff is supported by the generated build script and the independent HTTP replay. The trace has no verified `wasm-build/SKILL.md` read. [Chat receipt](receipts/tinygo.json) · [HTTP replay](tinygo-http.json)

## Matrix

| Case | Expected lead | Wasm entries read | Verified canonical guides | Exit |
| --- | --- | --- | --- | ---: |
| [`wasm-artifacts-positive`](receipts/wasm-artifacts-positive.json) | `wasm-artifacts` | `wasm-artifacts` | `guides/diagnose.md`, `wasm/component-compose.md` | 0 |
| [`wasm-artifacts-nearby`](receipts/wasm-artifacts-nearby.json) | `wasm-debugging` | `wasm-debugging` | `guides/diagnose.md` | 0 |
| [`wasm-build-positive`](receipts/wasm-build-positive.json) | `wasm-build` | `wasm-build` | `cloudflare/tinygo-worker.md` | 0 |
| [`wasm-build-nearby`](receipts/wasm-build-nearby.json) | `wasm-integration` | `wasm-integration` | `cloudflare/tinygo-worker.md` | 0 |
| [`wasm-debugging-positive`](receipts/wasm-debugging-positive.json) | `wasm-debugging` | `wasm-debugging` | `guides/diagnose.md` | 0 |
| [`wasm-debugging-nearby`](receipts/wasm-debugging-nearby.json) | `wasm-artifacts` | `wasm-artifacts` | `wasm/component-compose.md`, `guides/diagnose.md` | 0 |
| [`wasm-deploy-positive`](receipts/wasm-deploy-positive.json) | `wasm-deploy` | `wasm-deploy` | `cloudflare/release-and-observe.md`, `cloudflare/rust-worker-d1.md`, `cloudflare/compatibility-upgrades.md` | 0 |
| [`wasm-deploy-nearby`](receipts/wasm-deploy-nearby.json) | `wasm-integration` | `wasm-integration` | `cloudflare/rust-worker-d1.md` | 0 |
| [`wasm-design-positive`](receipts/wasm-design-positive.json) | `wasm-design` | `wasm-design` | `wasm/design/abi-memory.md`, `cloudflare/worker-abi.md` | 0 |
| [`wasm-design-nearby`](receipts/wasm-design-nearby.json) | `wasm-integration` | `wasm-integration` | `cloudflare/worker-abi.md` | 0 |
| [`wasm-integration-positive`](receipts/wasm-integration-positive.json) | `wasm-integration` | `wasm-integration` | `cloudflare/tinygo-worker.md` | 0 |
| [`wasm-integration-nearby`](receipts/wasm-integration-nearby.json) | `wasm-build` | `wasm-build` | `cloudflare/tinygo-worker.md` | 0 |
| [`wasm-reference-positive`](receipts/wasm-reference-positive.json) | `wasm-reference` | `wasm-reference` | `cloudflare/tinygo-worker.md` | 0 |
| [`wasm-reference-nearby`](receipts/wasm-reference-nearby.json) | `wasm-build` | `wasm-build` | `cloudflare/tinygo-worker.md` | 0 |
| [`wasm-security-positive`](receipts/wasm-security-positive.json) | `wasm-security` | `wasm-security` | `cloudflare/guest-capabilities.md` | 0 |
| [`wasm-security-nearby`](receipts/wasm-security-nearby.json) | `wasm-integration` | `wasm-integration` | `cloudflare/rust-module-worker.md`, `cloudflare/guest-capabilities.md` | 0 |
| [`wasm-testing-positive`](receipts/wasm-testing-positive.json) | `wasm-testing` | `wasm-testing` | `cloudflare/compatibility-upgrades.md` | 0 |
| [`wasm-testing-nearby`](receipts/wasm-testing-nearby.json) | `wasm-debugging` | `wasm-debugging` | `guides/diagnose.md`, `cloudflare/compatibility-upgrades.md`, `cloudflare/release-and-observe.md` | 0 |
| [`wasm-toolchain-positive`](receipts/wasm-toolchain-positive.json) | `wasm-toolchain` | `wasm-toolchain` | `cloudflare/tinygo-worker.md`, `cloudflare/rust-module-worker.md`, `wasm/design/host-boundaries.md`, `cloudflare/hot-path-port.md` | 0 |
| [`wasm-toolchain-nearby`](receipts/wasm-toolchain-nearby.json) | `wasm-tuning` | `wasm-tuning` | `guides/measure.md` | 0 |
| [`wasm-tuning-positive`](receipts/wasm-tuning-positive.json) | `wasm-tuning` | `wasm-tuning` | `guides/measure.md`, `cloudflare/hot-path-port.md` | 0 |
| [`wasm-tuning-nearby`](receipts/wasm-tuning-nearby.json) | `wasm-toolchain` | `wasm-toolchain` | `cloudflare/hot-path-port.md`, `wasm/design/host-boundaries.md` | 0 |
| [`js-control`](receipts/js-control.json) | `non-Wasm Workers workflow` | None verified | None verified | 0 |
| [`tinygo`](receipts/tinygo.json) | `wasm-integration` | `wasm-integration` | `cloudflare/tinygo-worker.md` | 0 |

## Controls

The JavaScript-only control used `wrangler`, `workers-development`, `workers-best-practices`. The local response showed HTTP `200` and `{"status":"ok"}`. [JavaScript control receipt](receipts/js-control.json)

The TinyGo replay compared the locally built and bundled Wasm and matched SHA-256 `8c3d332d9585d70634b56d9734faf7259ce347b79d9c1fd0169114250abac4db`. Two sequential and four overlapping requests returned HTTP `200` with `42`. The changed operand returned `43`. Restoring it returned `42`. [HTTP, interface, and bundle receipt](tinygo-http.json)

The listener check found no remaining listeners with working directories inside this run's scratch root. [Listener check](listener-cleanup.json)

Source and corpus fingerprints and the frozen candidate check are recorded together. [Integrity evidence](integrity.json)
