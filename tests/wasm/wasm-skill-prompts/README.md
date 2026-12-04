# Eleven Wasm skill sessions

Open a separate Codex chat for each Markdown prompt below, using `/Users/asmith/Documents/ChatGPT/Skills` as the project. Paste the complete prompt or attach it and ask Codex to carry it out. Each prompt includes its source paths, ownership, positive and nearby routing cases, commands for the Indexer and handoff tests, and a role-specific acceptance check.

| Prompt | Result to inspect |
| --- | --- |
| [wasm-reference](wasm-reference.md) | Versioned API, binding and tool lookups; a relocatable, verified Indexer fixture set |
| [wasm-build](wasm-build.md) | Pinned source-to-package build and consumable artifact inventory |
| [wasm-artifacts](wasm-artifacts.md) | Binary or component inventory and a contract-checked transformation |
| [wasm-toolchain](wasm-toolchain.md) | A host-specific toolchain or keep-JavaScript decision with a measurable gate |
| [wasm-design](wasm-design.md) | ABI ownership contract and checked WIT provider/consumer wiring |
| [wasm-integration](wasm-integration.md) | A guest invoked through the real host, including a local TinyGo Worker request |
| [wasm-testing](wasm-testing.md) | A versioned compatibility verdict and the final family acceptance matrix |
| [wasm-tuning](wasm-tuning.md) | Correctness-checked measurements and a budget decision |
| [wasm-debugging](wasm-debugging.md) | A reproduced failure, its earliest failing phase and a working control |
| [wasm-security](wasm-security.md) | Verified package identity, allowed capabilities and rejected fixture controls |
| [wasm-deploy](wasm-deploy.md) | A two-release rollback rehearsal preserving newer D1 state |

## Run order

1. The [Indexer snapshot](https://github.com/aRustyDev/agents/tree/929d4dd61a2fa7e9dd2526b3ef429e779cf20553/tests/wasm/indexer) is published. Each of the ten consumer prompts downloads that pinned revision into its own scratch directory and verifies the SHA-256 manifest before running the regression and handoff checks. Each role also tests a consumer with its own Wasm evidence.
2. Run the other roles in separate chats. Once **wasm-build** produces its versioned TinyGo package, **wasm-integration** can consume it. Candidate skills and per-role evidence go under `Skills/wasm/`. The installed `~/.agents/skills/wasm-engineering/` stays read-only. The existing `Skills/wasm-engineering/docs/refs/` stays the single canonical OKF corpus.
3. Finish **wasm-testing** after all eleven candidates are staged. Its prompt owns the full fresh-chat matrix with all candidates and the original umbrella visible. Acceptance requires the eleven positive selections, eleven neighboring cases, one plain-JavaScript control, and one end-to-end TinyGo build-and-invoke chat. The last case verifies actual guest execution over HTTP on local workerd, including repeated requests and a changed-operand check.

The files in this pack are implementation prompts. Runtime receipts, discovery evidence and pass/fail results are produced by the sessions when the candidates exist.
