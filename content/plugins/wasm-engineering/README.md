# Wasm Engineering

Install eleven WebAssembly skills together. Each skill includes its own reference
guides, examples, and helper scripts where needed.

## Install

In Claude Code, add the marketplace and install the plugin.

```text
/plugin marketplace add aRustyDev/agents
/plugin install wasm-engineering@arustydev
```

From a checkout, run `claude --plugin-dir ./content/plugins/wasm-engineering`
at the repository root. For an Agent Plugins 1.0 client, install the
`content/plugins/wasm-engineering` directory using the client's plugin installer.

## Skills

| Skill | Use it to |
| --- | --- |
| [wasm-artifacts](skills/wasm-artifacts/SKILL.md) | Inspect existing binaries and report their interfaces. |
| [wasm-build](skills/wasm-build/SKILL.md) | Compile, link, and package Wasm for a named host. |
| [wasm-debugging](skills/wasm-debugging/SKILL.md) | Diagnose and repair an observed Wasm failure. |
| [wasm-deploy](skills/wasm-deploy/SKILL.md) | Make a Cloudflare Workers release, hold, or rollback decision. |
| [wasm-design](skills/wasm-design/SKILL.md) | Design a Wasm ABI or WIT interface. |
| [wasm-integration](skills/wasm-integration/SKILL.md) | Verify a live call or HTTP response through the intended host. |
| [wasm-reference](skills/wasm-reference/SKILL.md) | Look up versioned facts or commands in primary sources. |
| [wasm-security](skills/wasm-security/SKILL.md) | Evaluate a producer, artifact, or security boundary. |
| [wasm-testing](skills/wasm-testing/SKILL.md) | Verify correctness across named host or toolchain configurations. |
| [wasm-toolchain](skills/wasm-toolchain/SKILL.md) | Decide whether to use Wasm and choose a compiler, target, and startup model. |
| [wasm-tuning](skills/wasm-tuning/SKILL.md) | Measure and optimize size, startup, latency, or throughput. |

Ask for the desired outcome or invoke a skill directly, for example
`/wasm-engineering:wasm-artifacts` in Claude Code.
