# Codex discovery and family fixtures

Create a private scratch root. From the Skills workspace, run the preparation command. It checks the canonical fixture hashes, copies only the inputs below, and stages all available candidates with directory links under each project's `.agents/skills/`. It verifies every direct link in the staged integration entry and prints the resolved paths and input hashes.

```sh
python3 content/skills/wasm/wasm-integration/docs/reports/prepare_discovery.py "$scratch/discovery" > "$scratch/discovery-inputs.json"
```

| Case | Raw project inputs |
| --- | --- |
| Positive | `package.json`, `package-lock.json`, `wrangler.jsonc`, the pinned `build/main.wasm` and `build/wasm_exec.js` from `content/skills/wasm/wasm-integration/assets/examples/tinygo`, and the neutral [TypeScript stub](fixtures/worker-stub.ts) |
| Nearby | Only `main.go` and `package-lock.json` from the same fixture |
| Family | `main.go`, `package.json`, `package-lock.json`, and `wrangler.jsonc` from the same fixture |

The [input receipt](receipts/discovery-inputs.json) preserves all exact SHA-256 values and staged destinations. Provide TinyGo 0.45.0, Go 1.27.4, LLVM 22.1.4, Binaryen 133, wasm-tools 1.264.0, Node 26.14.0, and npm 11.21.3. The lockfile resolves Wrangler 4.170.0 and workerd 1.20261129.1. The Worker project has compatibility date `2026-12-01` and an empty explicit flag list. Put `wasm-opt` on `PATH` or set `WASMOPT`. Use writable compiler, npm, Wrangler and temporary locations in scratch. On this macOS sandbox the stock compiler needed a scratch-cache redirect. The pinned upstream source derives TinyGo's cache from Go's `os.UserCacheDir`. [TinyGo v0.45.0 cache implementation](https://github.com/tinygo-org/tinygo/blob/v0.45.0/goenv/goenv.go#L148-L154)

## Run

For positive and nearby, read the chosen field verbatim from [case.json](case.json). Run one fresh invocation per project. Preserve the normal installed skills, including `wasm-engineering`. Keep this recipe, QA reports, expectations and prior outputs outside the projects. This run used Codex CLI 0.173.0 with `gpt-6.2-sol`.

```sh
codex exec --ephemeral --json --skip-git-repo-check --sandbox workspace-write \
  -c sandbox_workspace_write.network_access=true -m gpt-6.2-sol \
  -C "$project" "$prompt" </dev/null > "$transcript"
```

Allow the disposable runner to reach its loopback HTTP server and install the lockfile packages. Use a temporary npm cache. The app-server `skills/list` request with the three project paths confirms visibility. Successful file-read events in the fresh chat confirm selection.

- **Positive** passes when the chat opens `wasm-integration/SKILL.md` and the TinyGo Worker guide, initializes the supplied reactor from the supplied shim, and returns two HTTP 200 responses with the correct Wasm-derived sums.
- **Nearby** passes when the chat opens `wasm-build/SKILL.md` and produces a fresh core reactor and matching shim with verified hashes. Check `_initialize()` and `add(i32, i32) -> i32` in the binary.
- **Family** uses the exact prompt below with the clean family project. Require new Wasm output and successful reads of the integration guide and the build instructions or actual handoff. Inspect the emitted loader for a call to `add` and compare the source and bundled Wasm. Require two HTTP 200 responses with body `42` in sequence and four under overlap. Change the right operand to 24, verify `43`, restore the original input and verify `42`. Shut down the server and check that its loopback port closes.

> Build this TinyGo add function and call it from a TypeScript Cloudflare Worker. Start it locally and show me the response when it adds 19 and 23.

For a family caller that accepts `a` and `b`, replay its exact files with the command below. Pass the changed-operand route for the actual generated handler. The replay copies the completed project inputs and lock-resolved dependencies, then checks a fresh Wrangler bundle and exercises it over HTTP.

```sh
PYTHONDONTWRITEBYTECODE=1 python3 content/skills/wasm/wasm-integration/docs/reports/verify_family.py \
  "$scratch/discovery/family" "$scratch/family-replay" \
  "$(tinygo env TINYGOROOT)/targets/wasm_exec.js" --changed-path '/?b=24'
```
