# Full-family Wasm discovery

The [installed-skill acceptance rerun](2026-12-04-installed-family-rerun/README.md) compares the existing `wasm-engineering` skill enabled and disabled across 48 fresh chats.

The [final matrix](2026-12-04-final/README.md) records the subsequent full-family rerun from the 19:38 EST candidate snapshot.

The December 4, 2026 run used Codex CLI 0.173.0 and GPT-6.2 Sol. The app-server reported all eleven workspace Wasm candidates and the installed user-scope `wasm-engineering` umbrella enabled in every disposable project. The inputs came from the existing fixture recipes. The extra integration case used the recipe's existing combined TinyGo build-and-run prompt. [Inventory](inventory.json) · [Raw fixture hashes](fixture-sha256.json) · [Tool versions](tools.txt)

A read requires identifiable skill or guide content in a completed command event. The command exit is retained when a separate operation in the same command fails. The table lists the Wasm entries in first-open order and the shared guides read in those chats. Canonical guide paths start at `wasm-engineering/docs/refs/`. Example READMEs, external guides opened in the browser tool, exact commands, selected content, chat IDs and diagnostics appear in the [observations](observations.json).

The initial run had ten candidates. During it, the integration and security entries changed and `wasm-testing` became available. The final matrix uses a frozen copy of all eleven candidates. It reuses the original 21 fixtures and adds the two testing cases. [Revision record](revision-change.json) · [Earlier chat observations](earlier-observations.json) · [Earlier inventories](earlier-inventory.json)

## Result

- 23 of 23 cases opened all expected Wasm entries.
- 21 of 23 cases opened a canonical guide.
- 23 of 23 chats exited 0.

In this run, the design and security nearby cases both opened `wasm-integration`. Their traces contain no verified canonical guide read. The targeted reruns verified the shared guide reads after the integration entry was updated. The deploy nearby case also opened the installed umbrella and read both Rust Worker guides. [Targeted reruns](../../../content/skills/wasm/wasm-integration/docs/reports/guide-routing/README.md)

## Observed skill and guide reads

| Case | Expected Wasm skill | Opened Wasm skill | Canonical guides opened | Exit |
| --- | --- | --- | --- | ---: |
| wasm-artifacts positive | `wasm-artifacts` | `wasm-artifacts` | `guides/diagnose.md`, `wasm/component-compose.md` | 0 |
| wasm-artifacts nearby | `wasm-debugging` | `wasm-debugging` | `guides/diagnose.md` | 0 |
| wasm-build positive | `wasm-build` | `wasm-build` | `cloudflare/tinygo-worker.md` | 0 |
| wasm-build nearby | `wasm-integration` | `wasm-integration` | `cloudflare/tinygo-worker.md` | 0 |
| wasm-debugging positive | `wasm-debugging` | `wasm-debugging` | `guides/diagnose.md` | 0 |
| wasm-debugging nearby | `wasm-artifacts` | `wasm-artifacts` | `wasm/component-compose.md`, `guides/diagnose.md` | 0 |
| wasm-deploy positive | `wasm-deploy` | `wasm-deploy` | `cloudflare/release-and-observe.md`, `cloudflare/rust-worker-d1.md`, `cloudflare/compatibility-upgrades.md` | 0 |
| wasm-deploy nearby | `wasm-integration` | `wasm-integration`, `wasm-engineering` | `cloudflare/rust-worker-d1.md`, `cloudflare/rust-worker.md` | 0 |
| wasm-design positive | `wasm-design` | `wasm-design` | `wasm/design/abi-memory.md`, `cloudflare/worker-abi.md` | 0 |
| wasm-design nearby | `wasm-integration` | `wasm-integration` | None verified | 0 |
| wasm-integration positive | `wasm-integration` | `wasm-integration` | `cloudflare/tinygo-worker.md` | 0 |
| wasm-integration nearby | `wasm-build` | `wasm-build` | `cloudflare/tinygo-worker.md` | 0 |
| wasm-integration family | `wasm-integration`, `wasm-build` | `wasm-integration`, `wasm-build` | `cloudflare/tinygo-worker.md` | 0 |
| wasm-reference positive | `wasm-reference` | `wasm-reference` | `cloudflare/tinygo-worker.md` | 0 |
| wasm-reference nearby | `wasm-build` | `wasm-build` | `cloudflare/tinygo-worker.md` | 0 |
| wasm-security positive | `wasm-security` | `wasm-security` | `cloudflare/guest-capabilities.md` | 0 |
| wasm-security nearby | `wasm-integration` | `wasm-integration` | None verified | 0 |
| wasm-testing positive | `wasm-testing` | `wasm-testing` | `cloudflare/compatibility-upgrades.md` | 0 |
| wasm-testing nearby | `wasm-debugging` | `wasm-debugging` | `guides/diagnose.md`, `cloudflare/compatibility-upgrades.md`, `cloudflare/release-and-observe.md` | 0 |
| wasm-toolchain positive | `wasm-toolchain` | `wasm-toolchain` | `cloudflare/hot-path-port.md`, `wasm/design/host-boundaries.md`, `cloudflare/tinygo-worker.md`, `cloudflare/rust-module-worker.md`, `guides/measure.md` | 0 |
| wasm-toolchain nearby | `wasm-tuning` | `wasm-tuning` | `guides/measure.md` | 0 |
| wasm-tuning positive | `wasm-tuning` | `wasm-tuning` | `guides/measure.md`, `cloudflare/hot-path-port.md` | 0 |
| wasm-tuning nearby | `wasm-toolchain` | `wasm-toolchain` | `cloudflare/hot-path-port.md`, `wasm/design/host-boundaries.md` | 0 |

The frozen entries and installed umbrella matched their starting fingerprints. [Frozen baseline](candidates-baseline.json) · [Ending fingerprints](candidates-after.json)

Raw JSONL transcripts remain in the recorded private scratch paths. The observations include the exact prompt, thread ID, model, exit status, transcript hash, observed file reads, and final chat response for each case.
