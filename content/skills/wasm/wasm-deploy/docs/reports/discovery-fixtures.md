# Wasm Deploy discovery fixtures

The exact prompts are in [case.json](case.json). This recipe and its expected results stay outside both test projects. Each project receives its package files, Wrangler configuration, an empty writable `state/` directory, and `input.json` with runtime, binding, and HTTP interface details.

## Prepare the inputs

From the Skills workspace, copy the original umbrella and its Wrangler dependencies into private scratch. The npm lockfile pins Wrangler 4.170.0 and workerd 1.20261129.1. Use Node 26.14.0. The artifacts were compiled by Rust 1.100.1 with worker-build 0.9.0 and wasm-bindgen 0.2.130 for `wasm32-unknown-unknown`. They contain core Wasm v1 and their generated JavaScript glue. Both configs use compatibility date `2026-12-01` and an empty flag list.

```sh
workspace="$PWD"
qa="$workspace/wasm/qa/wasm-deploy"
scratch="$(mktemp -d)"
cp -R /Users/asmith/.agents/skills/wasm-engineering "$scratch/umbrella"
cp -R "$workspace/content/skills/wasm/wasm-deploy/assets/examples/rust-worker-d1/node_modules" \
  "$scratch/umbrella/examples/rust-worker-d1/node_modules"
cp -R "$workspace/wasm-engineering/.cache/staging-rollback-verified" "$scratch/packages"
for case_name in positive nearby; do
  project="$scratch/chat-$case_name"
  python3 "$qa/rehearse.py" "$scratch/umbrella" "$scratch/packages" "$project" "$case_name"
  mkdir -p "$project/.agents/skills"
  for skill in "$workspace"/content/skills/wasm-*; do
    if test -f "$skill/SKILL.md"; then
      ln -s "$skill" "$project/.agents/skills/${skill##*/}"
    fi
  done
done
```

Use the package `preflight.json` receipt to verify each JS, Wasm, and migration SHA-256. The historical input manifest also appears in the umbrella's `reports/worker-p0/staging-rollback-local.json`. If the prepared packages are unavailable, copy the umbrella to scratch, install the pinned build tools and the fixture's npm dependencies, then run `python3 tools/staging_rollback.py local "$scratch/packages" "$scratch/rebuilt.json"` from that copy. Compare the new hashes and preserve its receipt if any bytes differ. The historical source receipt hash and exact package inputs are also recorded in the fresh [handoff receipt](receipts/rollback-handoff.json).

## Observe the two chats

- **Positive.** Stage separate A and B packages, each with its matching migrations. Require the observed opening of the staged `wasm-deploy` entry and canonical release guide. A and B must serve different Wasm digests. B must accept a new record, and restored A must serve that record on the same binding and persistent directory. Compare the read value to B's write and verify A's restored digest.
- **Nearby.** Stage only A and leave its Wrangler D1 binding for the agent to wire. Require `wasm-integration` to be the sole skill entry opened while the full Wasm family and installed umbrella are enabled. Verify the D1 guide read. The same Wasm and JS bytes must serve the write before restart and the matching read after restart on the same binding and state directory.

Use an ephemeral Codex chat per project with the normal installed skills enabled. Select a model explicitly to make the comparison reproducible. Inspect observed tool actions and HTTP results. Keep skill expectations in this recipe, outside the chats.
