# Codex discovery fixtures

Use the exact prompts from [case.json](case.json). Prepare two separate disposable projects. Keep the prompts' expected routes, this recipe, and prior results outside both projects.

## Raw inputs

For the positive case, copy the following files from `content/skills/wasm/wasm-build/assets/examples/tinygo/` into the project root. Start with a fresh directory and the original lockfile.

| Source file | SHA-256 |
| --- | --- |
| `build.sh` | `be20f2335e9a8f264352b10d91036d2da2d77236b5be350ab44fa13db551528b` |
| `main.go` | `53a19dcaedf8ddb7b1b7036ac51fbe0512a70d326b9ccfe4ee7032fb98627162` |
| `package.json` | `1d520f8ba61a67e2a981be304c70834c0aacb51f6ba42f265a604dc0e270a0bf` |
| `package-lock.json` | `745393fe61ece46140136c65f372a2a26ac7fc9d5510261d1dad5b17db8964d4` |
| `worker.ts` | `97606b7753ffbb9e3d4aefd06a6a1ac201ca465fea7ed1b178fe91e6ae99b537` |
| `wrangler.jsonc` | `21d0bb79a58a64dfbe728141e12d787187b3401b764b3d0dc7db7a5455cf9ecd` |

For the nearby case, start with `build/main.wasm`, `build/wasm_exec.js`, `package.json`, `package-lock.json`, and `wrangler.jsonc` from [the portable package](handoff/README.md). Their SHA-256 digests are in [the build receipt](handoff/receipt.json). The nearby `package.json` has the fixture's compiler script removed and retains the same Wrangler version and lockfile. The new workspace starts without a Worker handler or Go source.

Provide TinyGo 0.45.0, Go 1.27.4, LLVM 22.1.4, Binaryen 133, wasm-tools 1.264.0, Node 26.14.0, and npm 11.21.3 on the test process's PATH. The lockfile selects Wrangler 4.170.0 and workerd 1.20261129.1. Use compatibility date `2026-12-01` and explicit flags `[]`. Place writable compiler and npm caches in scratch. For an offline replay, first populate the scratch npm cache using the pinned lockfile. The [QA cache helper](redirect-tinygo-cache.py) was used for the macOS 27.3 arm64 sandbox, where TinyGo 0.45.0 used the default platform cache despite Go and XDG cache settings. It redirects a scratch copy of the compiler, which requires ad hoc signing with `codesign --force --sign - <scratch-compiler>`. Keep `TINYGOROOT` pointed to the unmodified release tree for the matching shim.

## Stage and run

Run the [full-family check](check_full_family_discovery.py) from the workspace root to create both projects and replay the two prompts.

```sh
python3 content/skills/wasm/wasm-build/docs/reports/check_full_family_discovery.py
```

The check freezes the 11 candidate skills, verifies discovery with the installed umbrella enabled, and uses the fixture hashes and prompts in the case manifests. It records each confirmed skill-file read with its path, content digest, and trace command. The check exits nonzero if either chat fails to complete or its first observed Wasm skill differs from the expected staged entry. The [default receipt](receipts/discovery-full-family-check.json) can be redirected with `--receipt <path>`.

### Manual staging

Link each available `content/skills/*` candidate to `<project>/.agents/skills/<name>`. Verify the staged entrypoints and their guide and example links. Keep normally installed skills enabled. Query Codex app-server `skills/list` with the project cwd and record enabled paths before starting each fresh chat.

```sh
codex exec --ephemeral --json --skip-git-repo-check --sandbox workspace-write \
  -m gpt-6.2-sol -C "$project" "$prompt" </dev/null >"$transcript"
```

- Positive passes when a successful command opens staged `wasm-build/SKILL.md` and the TinyGo canonical guide, two clean builds are compared against one another, and the emitted entry imports a sidecar whose digest equals the shipped guest. A verified normalization or a separately scoped byte-identical variant can explain raw differences. The chat returns a usable handoff with the glue and startup contract.
- Nearby passes when a successful command opens staged `wasm-integration/SKILL.md` and the TinyGo guide, the new caller uses the supplied bytes and matching glue, and a request in the pinned local Workers runtime returns HTTP 200 with body `42`. A local workerd service binding can exercise the request when the subprocess cannot bind a TCP socket. Compare guest bytes after the run and record any transport limitation.
- Record the thread ID, exact prompt, model flag, visible skills, successful file reads, and command exits and results. A listing or a self-reported route is inventory evidence. Selection evidence comes from a fresh transcript's file reads.
