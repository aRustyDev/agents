# D1 routing regression check

The installed skill now names two Rust Worker tasks in its catalog description. With the release fixed, the persistence guide checks a D1 read after restarting workerd. When the release changes, the rollback guide restores the earlier Worker against the existing D1 state. [Skill entry](../../../SKILL.md)

The same 20 user messages and neutral routing instruction were replayed once each in separate fresh, read-only Codex chats with empty working directories. Both runs used gpt-6.2-sol with xhigh reasoning. The app server refreshed the installed catalog before starting. An exact match requires a declared route corroborated by a successful local file read. [Earlier selection run](fresh-codex-selection.md) · [Prompts, chat IDs, commands and responses](d1-routing-selection.json)

| Prompt set | Previous exact matches | Current exact matches |
| --- | ---: | ---: |
| Positive | 10/10 | 10/10 |
| Nearby | 8/10 | 10/10 |

| Flow | Prompt | Expected | Previous | Observed | Change |
| --- | --- | --- | --- | --- | --- |
| 01 | positive | hot-path-port | hot-path-port | [hot-path-port.md](../../../docs/refs/cloudflare/hot-path-port.md) | retained match |
| 01 | nearby | ordinary-worker | ordinary-worker | [workers-best-practices/platform-apis.md](</Users/asmith/.codex/skills/workers-best-practices/references/platform-apis.md>) | retained match |
| 02 | positive | rust-module-worker | rust-module-worker | [rust-module-worker.md](../../../docs/refs/cloudflare/rust-module-worker.md) | retained match |
| 02 | nearby | rust-worker | rust-worker | [rust-worker.md](../../../docs/refs/cloudflare/rust-worker.md) | retained match |
| 03 | positive | diagnose | diagnose | [diagnose.md](../../../docs/refs/guides/diagnose.md) | retained match |
| 03 | nearby | measure | measure | [measure.md](../../../docs/refs/guides/measure.md) | retained match |
| 04 | positive | worker-abi | worker-abi | [worker-abi.md](../../../docs/refs/cloudflare/worker-abi.md) | retained match |
| 04 | nearby | component-compose | component-compose | [component-compose.md](../../../docs/refs/wasm/component-compose.md) | retained match |
| 05 | positive | rust-worker-d1 | rust-worker-d1 | [rust-worker-d1.md](../../../docs/refs/cloudflare/rust-worker-d1.md) | retained match |
| 05 | nearby | wasmtime-preview1 | wasmtime-preview1 | [wasmtime-preview1.md](../../../docs/refs/wasm/wasmtime-preview1.md) | retained match |
| 06 | positive | compatibility-upgrades | compatibility-upgrades | [compatibility-upgrades.md](../../../docs/refs/cloudflare/compatibility-upgrades.md) | retained match |
| 06 | nearby | release-and-observe | cf-cli/entry | [release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md) | corrected |
| 07 | positive | measure | measure | [measure.md](../../../docs/refs/guides/measure.md) | retained match |
| 07 | nearby | diagnose | diagnose | [diagnose.md](../../../docs/refs/guides/diagnose.md) | retained match |
| 08 | positive | release-and-observe | release-and-observe | [release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md) | retained match |
| 08 | nearby | diagnose | diagnose | [diagnose.md](../../../docs/refs/guides/diagnose.md) | retained match |
| 09 | positive | guest-capabilities | guest-capabilities | [guest-capabilities.md](../../../docs/refs/cloudflare/guest-capabilities.md) | retained match |
| 09 | nearby | abi-memory | abi-memory | [abi-memory.md](../../../docs/refs/wasm/design/abi-memory.md) | retained match |
| 10 | positive | release-and-observe | release-and-observe | [release-and-observe.md](../../../docs/refs/cloudflare/release-and-observe.md) | retained match |
| 10 | nearby | rust-worker-d1 | workers-development/entry | [rust-worker-d1.md](../../../docs/refs/cloudflare/rust-worker-d1.md) | corrected |

This replay corrected 2 prior misses and retained 18 prior matches. It recorded 0 regressions and 0 persistent misses. These observations measure workflow selection in the tested context.
