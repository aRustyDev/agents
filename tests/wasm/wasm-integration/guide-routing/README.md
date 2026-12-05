# Wasm integration guide routing

The [updated integration entry](../../../../content/skills/wasm-integration/SKILL.md) directs fixed Worker buffer ABIs and approved Rust packages to the shared guides before the first probe. Skill Creator validation passed for the workspace entry and the staged copy.

Each fresh chat received the exact nearby prompt and fixture bytes from the [full-family baseline](../../family-discovery/README.md). The staged set used all 11 candidates with the previous revisions of the other ten and kept the installed `wasm-engineering` umbrella enabled. Both raw fixture manifests matched the baseline. [Fixture hashes](fixture-sha256.json) · [Candidate hashes](candidate-sha256.json) · [Codex inventory](inventory.json)

| Case | Fresh chat | Observed reads |
| --- | --- | --- |
| Design nearby | `01a2439d-075e-79c2-aa8e-8ec3a9ee9ab3` | Opened the staged integration entry and read the [Workers buffer ABI guide](../../../../content/skills/wasm-engineering/docs/refs/cloudflare/worker-abi.md). The guide read completed at `item_4` with exit 0. |
| Security nearby | `01a2439d-075c-73c2-b650-01ebe4179208` | Opened the staged integration entry and read the [Rust module guide](../../../../content/skills/wasm-engineering/docs/refs/cloudflare/rust-module-worker.md) and the [guest capabilities guide](../../../../content/skills/wasm-engineering/docs/refs/cloudflare/guest-capabilities.md). Both guides were read in `item_10`, which exited 0. |

Both chats exited 0. The design chat's local vector check returned HTTP 200 for memory growth and HTTP 422 for the supplied rejected input, with zero outstanding allocations in both cases. The security chat's local workerd check returned HTTP 200 with body `42` using the approved import.

The [observations](observations.json) record the exact prompts, successful read commands, matching guide content and SHA-256 values, chat exit statuses, final responses, and the original thread IDs.
