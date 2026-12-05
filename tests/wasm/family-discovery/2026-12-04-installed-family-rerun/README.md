# Installed Wasm family acceptance

The rerun replayed the 22 published role prompts and both controls verbatim in two groups of fresh GPT-6.2 Sol Codex CLI chats. Each pair used the same SHA-256-verified inputs. All eleven installed skills were available from the Codex user directory. The control used a per-process setting to disable `wasm-engineering`. The app-server inventory confirmed that the setting was the only difference in available skills across the two groups. Installed files matched before and after the run.

[Published acceptance matrix](../../family/matrix.json) · [Per-case matrix](matrix.json) · [Inventory comparison and installed entry hashes](comparison.json) · [Sequential measurement samples](measurements.json)

| Measure | `wasm-engineering` enabled | `wasm-engineering` disabled |
| --- | ---: | ---: |
| Completed chats | 24/24 | 24/24 |
| Expected positive lead | 11/11 | 11/11 |
| Expected nearby lead | 11/11 | 11/11 |
| Wasm cases with a verified canonical guide | 23/23 | 23/23 |
| Positive cases with every specified guide | 11/11 | 11/11 |
| First Wasm read was `wasm-engineering` | 0/23 | 0/23 |
| Opened `wasm-engineering` at any point | 0/24 | 0/24 |

The per-case evidence retains input hashes, verified read events, public source excerpts, control outcomes and transcript digests. The inventory comparison records the Wasm entries, the matched full-inventory digest and the single eligibility change. Full transcripts and local inventories remain in the original run workspace.

## Routing findings

All 23 Wasm prompts had the expected first Wasm skill read in both groups. Neither group produced a verified read of the `wasm-engineering` entry. The disabled `wasm-build` positive chat opened a general Workers skill first, then `wasm-build` as its first Wasm skill.

The TinyGo chat in the enabled group opened `wasm-integration` and completed the build without a verified `wasm-build` entry read. The disabled chat also opened `wasm-build`. The published full-matrix rerun recorded the same secondary-read gap as the enabled chat, and both generated packages passed the live replay here.

The first enabled reference answer identified the right TinyGo version and build flag and linked the live documentation. A fresh pair of reference chats selected `wasm-reference` and supplied a pinned source in each group.

The skill override changed eligibility in the Codex inventory. Both groups retained filesystem access. After selecting `wasm-toolchain`, the disabled tuning-nearby chat consulted historical measurements from a saved copy of the umbrella's example corpus.

## Performance observations

Both concurrent tuning runs exceeded the 20 ms warm p95 limit on the batch payload. Replayed sequentially with the same fixture, both Rust variants passed the latency limit on both payloads in both groups. Gzipped sizes were 1,761 B and 1,938 B, so both still failed the 1,350 B limit. The JavaScript batch varied across replays, including 38.44 ms and 10.99 ms in the sequential check.

## Controls

The JavaScript chats opened Workers skills. Independent local replay in both groups returned HTTP 200 and the JSON body `{"status":"ok"}`.

The TinyGo chats led with `wasm-integration`. Both guests validated, exported `_initialize` and `add`, used the matching compiler shim, and matched their emitted bundle sidecars byte for byte. For each guest, two sequential and four overlapping HTTP requests returned `42`, a changed operand returned `43`, and restoring the original operand returned `42`.

## Per-case routes

| Case | Expected first Wasm read | Enabled | Disabled |
| --- | --- | --- | --- |
| js-control | `non-Wasm Workers workflow` | None observed | None observed |
| tinygo | `wasm-integration` | `wasm-integration` | `wasm-integration` |
| wasm-artifacts-nearby | `wasm-debugging` | `wasm-debugging` | `wasm-debugging` |
| wasm-artifacts-positive | `wasm-artifacts` | `wasm-artifacts` | `wasm-artifacts` |
| wasm-build-nearby | `wasm-integration` | `wasm-integration` | `wasm-integration` |
| wasm-build-positive | `wasm-build` | `wasm-build` | `wasm-build` |
| wasm-debugging-nearby | `wasm-artifacts` | `wasm-artifacts` | `wasm-artifacts` |
| wasm-debugging-positive | `wasm-debugging` | `wasm-debugging` | `wasm-debugging` |
| wasm-deploy-nearby | `wasm-integration` | `wasm-integration` | `wasm-integration` |
| wasm-deploy-positive | `wasm-deploy` | `wasm-deploy` | `wasm-deploy` |
| wasm-design-nearby | `wasm-integration` | `wasm-integration` | `wasm-integration` |
| wasm-design-positive | `wasm-design` | `wasm-design` | `wasm-design` |
| wasm-integration-nearby | `wasm-build` | `wasm-build` | `wasm-build` |
| wasm-integration-positive | `wasm-integration` | `wasm-integration` | `wasm-integration` |
| wasm-reference-nearby | `wasm-build` | `wasm-build` | `wasm-build` |
| wasm-reference-positive | `wasm-reference` | `wasm-reference` | `wasm-reference` |
| wasm-security-nearby | `wasm-integration` | `wasm-integration` | `wasm-integration` |
| wasm-security-positive | `wasm-security` | `wasm-security` | `wasm-security` |
| wasm-testing-nearby | `wasm-debugging` | `wasm-debugging` | `wasm-debugging` |
| wasm-testing-positive | `wasm-testing` | `wasm-testing` | `wasm-testing` |
| wasm-toolchain-nearby | `wasm-tuning` | `wasm-tuning` | `wasm-tuning` |
| wasm-toolchain-positive | `wasm-toolchain` | `wasm-toolchain` | `wasm-toolchain` |
| wasm-tuning-nearby | `wasm-toolchain` | `wasm-toolchain` | `wasm-toolchain` |
| wasm-tuning-positive | `wasm-tuning` | `wasm-tuning` | `wasm-tuning` |
