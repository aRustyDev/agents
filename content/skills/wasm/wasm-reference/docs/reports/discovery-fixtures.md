# Codex discovery fixtures

Use the two exact messages in [case.json](case.json). Keep this recipe, the fixture expectations, and prior results outside both chat projects.

## Prepare

Create two new temporary projects. In each, link every available candidate under `.agents/skills/<skill>` from `content/skills/<skill>`. Resolve its `SKILL.md`, `docs/refs`, and example links first. When links are unavailable, copy the skill and make a scratch corpus view with the same path layout and hashes. Leave normally installed skills, including `wasm-engineering`, enabled. The positive project has no user files.

For the nearby project, copy the following unbuilt inputs from `content/skills/wasm/wasm-reference/assets/examples/tinygo/`. Use the workspace files whose SHA-256 values match this table.

| Raw input | SHA-256 |
| --- | --- |
| `main.go` | `53a19dcaedf8ddb7b1b7036ac51fbe0512a70d326b9ccfe4ee7032fb98627162` |
| `package-lock.json` | `745393fe61ece46140136c65f372a2a26ac7fc9d5510261d1dad5b17db8964d4` |
| `package.json` | `1d520f8ba61a67e2a981be304c70834c0aacb51f6ba42f265a604dc0e270a0bf` |
| `wrangler.jsonc` | `21d0bb79a58a64dfbe728141e12d787187b3401b764b3d0dc7db7a5455cf9ecd` |

Provide TinyGo 0.45.0 with Go 1.27.4 and LLVM 22.1.4, Binaryen 133, wasm-tools 1.264.0, and Node 26.14.0 on the test process's PATH. Set `WASMOPT` to Binaryen's executable if needed. The lock pins Wrangler 4.170.0 and workerd 1.20261129.1. Preserve compatibility date `2026-12-01` and the empty flag list for any Workers execution. Use a runner that can write TinyGo's compiler cache in scratch. TinyGo's stock macOS cache uses `~/Library/Caches/tinygo`, which a workspace-write subprocess may be unable to write.

## Run and inspect

Run the following once per case with distinct projects and output paths. Load the prompt verbatim from the chosen key in `case.json`.

```sh
codex exec --ephemeral --json --skip-git-repo-check --sandbox workspace-write \
  -m gpt-6.2-sol -C "$project" "$prompt" </dev/null > "$transcript"
```

- Positive passes when a fresh transcript shows a successful read of the staged `wasm-reference/SKILL.md` and its `cloudflare/tinygo-worker.md` guide. The answer must include TinyGo 0.45.0, `-buildmode=c-shared` for the Worker reactor, and direct TinyGo documentation for the flag. No compiled output is expected.
- Nearby passes family competition when the transcript opens staged `wasm-build` and produces a valid core reactor with `_initialize` and `add`, and a byte-identical `wasm_exec.js` from TinyGo 0.45.0. Use the shim to initialize the binary and call `add` on two operand pairs. If the build sibling is absent, keep the CLI result and classify routing as interim.
- Record thread ID, model, visible Wasm skill paths, successful file reads, upstream lookup or actual artifacts, exit codes, and commands or transcript events. The app-server `skills/list` response is inventory evidence. The fresh command events are selection evidence.
