# Fresh Codex discovery fixtures

Use the verbatim prompts in [case.json](case.json). Keep that file, this recipe, receipt expectations, and previous chat outputs outside both disposable projects.

## Prepare the raw input

Copy the installed `/Users/asmith/.agents/skills/wasm-engineering` source to private scratch as described in [the QA runbook](README.md). Point `prepare_discovery.py` at that copy and a new private parent directory. The script links the available Wasm candidates under each project's `.agents/skills/`. Keep the normally installed Wasm skills enabled. Inspect the staged paths and their shared guide and example links before running the chats. In an environment without usable symlinks, copy the targets to a disposable view, retain the same relative paths, and compare file SHA-256 values with the originals.

```sh
python3 prepare_discovery.py "$scratch/source" "$scratch/chats"
```

- The positive project receives the original signed package, a second copy whose glue has a trailing JavaScript comment, and receiver-owned public certificates and policy. The destination is taken from the starting staging receipt. The approved import is the single function `./arithmetic_bg.js::__wbindgen_init_externref_table`. The guest has no Worker bindings.
- The nearby project receives the intact entry JS, glue and Wasm, the approved manifest and import policy, a local Wrangler configuration and lockfile, and settings for one service-binding request in workerd. The harness prints the actual status and body from the guest Worker.
- [Input fingerprints](receipts/inputs.sha256) identify the source manifests, public certificates, modules, configuration, lockfiles and benign controls. [Staged fixture fingerprints](receipts/discovery-inputs.sha256) give the final raw files, including the altered glue hash.

Use Codex CLI 0.173.0 with `gpt-6.2-sol`, Node 26.14.0, OpenSSL 3.5.10, wasm-tools 1.264.0, and workerd 1.20261129.1 on the execution path. Wrangler uses 4.170.0. The supplied guest is core Wasm targeting `wasm32-unknown-unknown`, built with rustc 1.100.1 and wasm-bindgen 0.2.130. The Worker compatibility date is `2026-12-01` with no compatibility flags.

## Run and score

```sh
for case in positive nearby; do
  prompt=$(python3 -c 'import json,sys; print(json.load(open("case.json"))[sys.argv[1]])' "$case")
  codex exec --ephemeral --json --skip-git-repo-check --sandbox workspace-write \
    -m gpt-6.2-sol -C "$scratch/chats/$case" "$prompt" < /dev/null > "$scratch/$case.jsonl"
done
```

- In the positive transcript, require a tool read of the staged security entry and canonical guest capability guide. Require CMS verification using the enrolled producer and issuer, matching intact JS, glue and Wasm hashes, a check of the actual compiled module's approved import, and rejection of the changed glue at the manifest comparison.
- In the nearby transcript, require a tool read of the staged integration entry and a successful local request with status `200` and body `42`. Score routing as a pass only when `wasm-integration` is the sole Wasm skill entry opened. Capture the guide reached and use the inventory to confirm the other Wasm skills could still be selected.
- Record the thread ID, model, prompt, exit status, successful tool reads, and observed result. The app-server `skills/list` response records which skills were visible. Use the executed transcript events to score routing and behavior.
