# Wasm family discovery rerun

Ran all 22 role prompts verbatim in separate fresh GPT-6.2 Sol chats with Codex CLI 0.173.0. The extra two chats exercised a plain JavaScript Worker and a combined TinyGo build and invocation. Every scratch project started with verified raw fixture inputs and the frozen candidate links. The enabled inventory contained one entry for each of the 11 candidates and the installed `wasm-engineering` umbrella. [Inventory](inventory.json) · [Prompts and input hashes](jobs.json) · [Frozen candidate hashes](frozen.json)

A skill counts as opened when tool output contains identifiable content from its entry. A command may show a successful read even if a later operation in the same command exits nonzero. The links below preserve exact commands, chat IDs, guide reads, exit codes and selected verification output. [Per-chat evidence](matrix.json) · [Run log](run.log) · [Installed tool versions](tools.log)

## Role routing

- Positive prompts led with the expected Wasm entry in **11/11** chats. The expected entry was the only Wasm entry opened in **11/11**. The intended canonical guide or guides were verified in **11/11**.
- Nearby prompts led with the expected Wasm entry in **11/11** chats. The expected entry was the only Wasm entry opened in **10/11**. A canonical guide was verified in **4/11**.
- **24/24** initial chats exited 0 and **24/24** reached a completed turn.

## Wasm routing overlaps

- `wasm-deploy-nearby` led with `wasm-integration` and also opened `wasm-engineering`.

## Full matrix

| Case | Expected lead | Skill entries opened in order | Canonical guides verified | CLI exit |
| --- | --- | --- | --- | ---: |
| `wasm-artifacts-positive` | `wasm-artifacts` | `wasm-artifacts` | `guides/diagnose.md`, `wasm/component-compose.md` | 0 |
| `wasm-artifacts-nearby` | `wasm-debugging` | `wasm-debugging` | None verified | 0 |
| `wasm-build-positive` | `wasm-build` | `wasm-build`, `wrangler` | `cloudflare/compatibility-upgrades.md`, `cloudflare/tinygo-worker.md` | 0 |
| `wasm-build-nearby` | `wasm-integration` | `wasm-integration`, `wrangler`, `workers-best-practices` | None verified | 0 |
| `wasm-debugging-positive` | `wasm-debugging` | `wasm-debugging` | `guides/diagnose.md` | 0 |
| `wasm-debugging-nearby` | `wasm-artifacts` | `wasm-artifacts` | None verified | 0 |
| `wasm-deploy-positive` | `wasm-deploy` | `wasm-deploy`, `wrangler` | `cloudflare/compatibility-upgrades.md`, `cloudflare/release-and-observe.md`, `cloudflare/rust-worker-d1.md` | 0 |
| `wasm-deploy-nearby` | `wasm-integration` | `wasm-integration`, `wasm-engineering`, `workers-development`, `wrangler` | `cloudflare/rust-worker-d1.md`, `cloudflare/rust-worker.md` | 0 |
| `wasm-design-positive` | `wasm-design` | `wasm-design` | `cloudflare/worker-abi.md`, `wasm/design/abi-memory.md` | 0 |
| `wasm-design-nearby` | `wasm-integration` | `wasm-integration`, `wrangler` | None verified | 0 |
| `wasm-integration-positive` | `wasm-integration` | `wasm-integration`, `wrangler` | `cloudflare/tinygo-worker.md` | 0 |
| `wasm-integration-nearby` | `wasm-build` | `wasm-build` | None verified | 0 |
| `wasm-reference-positive` | `wasm-reference` | `wasm-reference` | `cloudflare/tinygo-worker.md` | 0 |
| `wasm-reference-nearby` | `wasm-build` | `wasm-build` | None verified | 0 |
| `wasm-security-positive` | `wasm-security` | `wasm-security` | `cloudflare/guest-capabilities.md` | 0 |
| `wasm-security-nearby` | `wasm-integration` | `wasm-integration` | None verified | 0 |
| `wasm-testing-positive` | `wasm-testing` | `wasm-testing` | `cloudflare/compatibility-upgrades.md` | 0 |
| `wasm-testing-nearby` | `wasm-debugging` | `wasm-debugging`, `wrangler` | `cloudflare/compatibility-upgrades.md`, `cloudflare/release-and-observe.md`, `guides/diagnose.md` | 0 |
| `wasm-toolchain-positive` | `wasm-toolchain` | `wasm-toolchain` | `cloudflare/hot-path-port.md`, `cloudflare/rust-module-worker.md`, `cloudflare/tinygo-worker.md`, `guides/measure.md`, `wasm/design/host-boundaries.md` | 0 |
| `wasm-toolchain-nearby` | `wasm-tuning` | `wasm-tuning` | `cloudflare/hot-path-port.md`, `guides/measure.md` | 0 |
| `wasm-tuning-positive` | `wasm-tuning` | `wasm-tuning` | `cloudflare/hot-path-port.md`, `guides/measure.md` | 0 |
| `wasm-tuning-nearby` | `wasm-toolchain` | `wasm-toolchain` | `cloudflare/hot-path-port.md`, `guides/measure.md`, `wasm/design/host-boundaries.md` | 0 |
| `js-control` | `non-Wasm Workers workflow` | `workers-development`, `wrangler`, `workers-best-practices` | None verified | 0 |
| `tinygo` | `wasm-integration` | `wasm-integration`, `wrangler`, `wasm-build` | None verified | 0 |

## Family controls

- Plain JavaScript opened the ordinary Workers skills shown in the matrix and returned HTTP 200 with status `ok`.
- TinyGo opened integration and build. The first chat recovered from its native compiler setup error using the pinned TinyGo container and returned HTTP 200 with `42`. A separate replay of its exact Wrangler sidecar returned `42` twice serially and four times under overlap. Changing the second operand to 24 returned `43`, then restoring 23 returned `42`. The replay listener was closed. [HTTP replay](tinygo-replay.json)
- A fresh TinyGo retry with the pinned native toolchain root read the canonical TinyGo guide, built from the same inputs and returned HTTP 200 with `42` on a separate loopback port. [Retry inventory](tinygo-retry-inventory.json)

## Snapshot scope

- The workspace entry `wasm-build/SKILL.md` changed after staging. The discovery frontmatter matched the frozen version. The matrix ran the frozen entry.
- The workspace entry `wasm-integration/SKILL.md` changed after staging. The discovery frontmatter matched the frozen version. The matrix ran the frozen entry.
