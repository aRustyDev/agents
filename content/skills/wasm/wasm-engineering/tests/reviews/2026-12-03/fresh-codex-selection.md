# Fresh Codex discovery and workflow selection

A fresh desktop chat listed the installed skill in its initial catalog and opened its SKILL.md. The installed entry matched the workspace entry and contained 20 distinct relative guide links. The user-scoped app-server catalog also reported the skill enabled. [Desktop discovery chat](codex://threads/01a23caa-570a-7363-936e-801197293b3a) · [Entry and catalog evidence](fresh-codex-selection.json)

Each saved prompt was the only user message in a fresh read-only Codex chat with an empty working directory. The same neutral instruction asked for one workflow and the most relevant guide, if available. Each observed route pairs a successful file read with the final answer. Two chats stopped at a skill entry. The prompt text and expected routes came from the earlier review. [Saved prompts](prompt-retrieval.json) · [Commands, hashes and answers](fresh-codex-selection.json)

| Flow | Positive prompt | Nearby prompt |
| --- | --- | --- |
| 01 | [hot-path-port.md](../../../docs/refs/cloudflare/hot-path-port.md) (match) | [workers-best-practices/platform-apis.md](</Users/asmith/.codex/skills/workers-best-practices/references/platform-apis.md>) (match) |
| 02 | [rust-module-worker.md](../../../docs/refs/cloudflare/rust-module-worker.md) (match) | [rust-worker.md](../../../docs/refs/cloudflare/rust-worker.md) (match) |
| 03 | [diagnose.md](../../../docs/refs/guides/diagnose.md) (match) | [measure.md](../../../docs/refs/guides/measure.md) (match) |
| 04 | [worker-abi.md](../../../docs/refs/cloudflare/worker-abi.md) (match) | [component-compose.md](../../../docs/refs/wasm/component-compose.md) (match) |
| 05 | [rust-worker-d1.md](../../../docs/refs/cloudflare/rust-worker-d1.md) (match) | [wasmtime-preview1.md](../../../docs/refs/wasm/wasmtime-preview1.md) (match) |
| 06 | [compatibility-upgrades.md](../../../docs/refs/cloudflare/compatibility-upgrades.md) (match) | [cf-cli/SKILL.md](</Users/asmith/.codex/skills/cf-cli/SKILL.md>) (expected release-and-observe) |
| 07 | [measure.md](../../../docs/refs/guides/measure.md) (match) | [diagnose.md](../../../docs/refs/guides/diagnose.md) (match) |
| 08 | [release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md) (match) | [diagnose.md](../../../docs/refs/guides/diagnose.md) (match) |
| 09 | [guest-capabilities.md](../../../docs/refs/cloudflare/guest-capabilities.md) (match) | [abi-memory.md](../../../docs/refs/wasm/design/abi-memory.md) (match) |
| 10 | [release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md) (match) | [workers-development/SKILL.md](</Users/asmith/.codex/skills/workers-development/SKILL.md>) (expected rust-worker-d1) |

The expected guide or ordinary Worker workflow was selected for **10/10 positive** and **8/10 nearby** prompts. Each row represents one run with the configured model, gpt-6.2-sol. The [earlier review](REVIEW.md) preserves the pre-installation comparison, runtime receipts and offline retrieval results.

Flow 06’s nearby prompt asked about rolling back after a D1 write. The chat opened Wrangler, found no project configuration, then chose the cf CLI entry. Flow 10’s nearby prompt kept the release fixed and asked about reopening a D1 record after restart. The chat chose the Workers development entry and described a Local Explorer check. Both reached plausible general workflows, but missed the expected Wasm-specific guides.
