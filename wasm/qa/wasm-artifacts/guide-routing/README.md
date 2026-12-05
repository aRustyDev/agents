# Positive artifact inventory guide routing

The [updated skill](../../../skills/wasm-artifacts/SKILL.md) directs inventory tasks to open the shared diagnosis guide before inspecting the binaries, and to open the component guide when the inventory may include a component. The links resolve relative to the staged entry. Skill Creator validation passed on the workspace and staged entries. [Validation](skill-validation.log)

The fresh chat `01a243e0-6512-7dc3-8429-6f3dc174d8e9` used Codex CLI 0.173.0 and GPT-6.2 Sol. It received the verbatim positive prompt and the same `amber.wasm` and `cobalt.wasm` bytes as the [full-family matrix](../../family-discovery/2026-12-04-final/README.md). The inventory verified all 11 current candidates and the installed `wasm-engineering` umbrella. Both fixture hashes and staged entry fingerprints matched at the ending check. [Fixture hashes](fixture-sha256.json) · [Skill inventory](inventory.json) · [Starting fingerprints](candidates-before.json) · [Ending fingerprints](candidates-after.json)

| Opened file | Tool event | Exit |
| --- | --- | ---: |
| Staged `wasm-artifacts/SKILL.md` | `item_2` | 0 |
| [Binary diagnosis guide](../../../../wasm-engineering/docs/refs/guides/diagnose.md) | `item_4` | 0 |
| [Component interface guide](../../../../wasm-engineering/docs/refs/wasm/component-compose.md) | `item_4` | 0 |

The chat exited 0. Node showed that the core module `amber.wasm` has no imports and that `answer(40)` returns `42`. The WIT inspection identified `cobalt.wasm` as a component exporting `example:math/arithmetic@0.1.0` with `double(input: s32) -> s32`. [Exact commands, observed guide content, and runtime output](observations.json)
