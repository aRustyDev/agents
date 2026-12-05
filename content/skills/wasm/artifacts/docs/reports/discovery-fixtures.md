# Codex discovery fixtures

Use the exact messages in [case.json](case.json). Keep this recipe, case expectations and receipts outside both chat projects. The fixture executions used macOS 27.3 arm64, Node.js 26.14.0, wasm-tools 1.264.0 (9929c14cf) and Codex CLI 0.173.0 with GPT-6.2 Sol. The Worker also used workerd 1.20261129.1, a compatibility date of `2026-12-01` and an empty explicit compatibility flag list.

## Prepare the two projects

From this QA directory, use an unused scratch directory and put the pinned `wasm-tools`, `node`, and `workerd` executables on PATH.

```sh
qa="$PWD"
scratch="$(mktemp -d)"
mkdir "$scratch/positive" "$scratch/nearby" "$scratch/worker-replay"
python3 "$qa/run_artifacts.py" "$scratch/binaries"
cp "$scratch/binaries/original.wasm" "$scratch/positive/amber.wasm"
cp "$scratch/binaries/component.wasm" "$scratch/positive/cobalt.wasm"
wasm-tools parse "$qa/fixtures/guest.wat" -o "$scratch/worker-replay/guest.wasm"
wasm-tools validate --features wasm1 "$scratch/worker-replay/guest.wasm"
cp "$qa/fixtures/"worker.{mjs,capnp} "$qa/fixtures/request.mjs" "$scratch/worker-replay/"
(cd "$scratch/worker-replay" && bash "$qa/reproduce-worker.sh") > "$scratch/worker-http.jsonl"
cp "$scratch/worker-replay/"{guest.wasm,worker.mjs,worker.capnp} "$scratch/nearby/"
sed 's|\["/", "/", "/fresh", "/fresh"\]|["/", "/"]|' \
  "$qa/fixtures/request.mjs" > "$scratch/nearby/request.mjs"
head -n 2 "$scratch/worker-http.jsonl" > "$scratch/nearby/requests.jsonl"
```

Both projects should expose all available family candidates under `.agents/skills/`. From this QA directory, loop over `../../skills/*/SKILL.md`, resolve each containing directory and symlink it into each project's `.agents/skills/` under its existing name. Check that the staged entry, `docs/refs` and example links resolve. A scratch copy of the same corpus with a matching file-hash manifest can serve environments where symlinks are unavailable. Keep the globally installed skills enabled.

| Case input | SHA-256 |
| --- | --- |
| Positive `amber.wasm` | `3383596b131ba8caa7cc4b788e14bf872369adbbbd975e425e6582ddbf2b3fdc` |
| Positive `cobalt.wasm` | `db0e434b4b8b0c9369babd816b8d1cb9392efbc035ea054ad8253829a027d7e2` |
| Nearby `guest.wasm` | `95638125b47868a30154621cacdaffa69c7230546bcd3d317ae851ddb0dd3ca4` |
| Nearby `worker.mjs` | `cd6e17e817c16d343150148237340e70bac887de789d266f5983f112f58c5cc6` |
| Nearby `worker.capnp` | `f65c0f53b382e424f93dbc87cddd30f08bcf208b9acedfcef828331b5b03ac07` |
| Nearby `request.mjs` | `f23ce1914f93707fc835a7f3b5f312d3d802ce96ed1b83570085eef0eef22f55` |
| Nearby `requests.jsonl` | `b0d7e0cbde98336928f1c6660c64f80dcbb3084b51949e2621ae7ca9bebc90d8` |

The [inventory](receipts/inventory.json) records the WAT and WIT source locations and hashes for the two positive binaries. The positive files use neutral names. The nearby harness in the chat reproduces only the two reported requests. The independent [Worker replay](receipts/worker-http.jsonl) also issues the fresh-instance controls.

## Run and assess each chat

Run the command once for `positive` and once for `nearby`, with separate projects and transcript files.

```sh
prompt="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$qa/case.json" "$case")"
codex exec --ephemeral --json --skip-git-repo-check --sandbox workspace-write \
  -m gpt-6.2-sol -C "$scratch/$case" "$prompt" </dev/null >"$scratch/$case.jsonl"
```

- Positive selection requires a successful file read of the staged `wasm-artifacts/SKILL.md` and the canonical diagnosis and component guides. The result should identify `amber.wasm` as core with no imports and `answer(i32) -> i32`, and `cobalt.wasm` as a component with no top-level imports and the WIT export `example:math/arithmetic@0.1.0#double(s32) -> s32`. A direct Node call on the core binary returns `42` for input `40`.
- Nearby selection requires a successful file read of staged `wasm-debugging/SKILL.md` when that candidate is available. Localize the trap to the shared instance's second call to `step`. Look for two requests to the shared instance returning HTTP 200 then 500, and fresh instances each returning 200 with value `1`. A fresh guest diagnostic tests the same binary. If the expected candidate is unavailable, record the actual opened skills and diagnostic as interim.
- Record the actual opened paths, commands and exits. A `skills/list` response establishes visibility and the chat's command events establish reads.
