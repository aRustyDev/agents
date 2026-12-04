# WebAssembly QA

- [Wasm reference evidence](wasm-reference/README.md) contains lookup receipts, the Codex discovery cases, and a synthetic handoff adapter.
- [Indexer snapshot](indexer/fixtures.json) maps names to the relative paths of the preserved Document Search fixtures. The [SHA-256 manifest](indexer/SHA256SUMS) covers all 50 files. The [generation receipt](indexer/receipts/generation.json) and [relocated checker receipts](indexer/receipts/relocated-layout/checks.json) retain the original commands and paths for provenance.
- The [Wasm prompt pack](wasm-skill-prompts/README.md) includes the run guide and all eleven prompts. [Download the ZIP](wasm-skill-prompts.zip).

## Verify from a checkout

Run these commands from the repository root. Keep the snapshot intact when making a private copy.

```sh
repo="$(git rev-parse --show-toplevel)"
scratch="$(mktemp -d)"
cp -R "$repo/tests/wasm/indexer" "$scratch/indexer"
(cd "$scratch/indexer" && shasum -a 256 -c SHA256SUMS)
uv run --with pyyaml python "$repo/tests/wasm/wasm-reference/check_reference.py"
```

Use the published decomposition and planning tools to replay the Indexer, manifest, and planning checks. If Playwright Chromium is missing, follow the [Indexer test guide](../../content/skills/microservice-decomposition/tests/indexer/test-guide.md).

```sh
decomposition="$repo/content/skills/microservice-decomposition"
planning="$repo/content/skills/microservice-planning"
v1="$scratch/indexer/v1/bundle"
refactor="$scratch/indexer/refactor/docs/microservices/architecture/refactor"
plan="$scratch/indexer/planning/docs/microservices/planning/plan"
(cd "$decomposition/tests/indexer" && uv run regression.py check "$v1")
python3 "$decomposition/scripts/validate_bundle.py" "$v1"
python3 "$planning/tests/check_handoff.py" "$plan" "$refactor/index.md"
```

The snapshot also includes the [original architecture handoff result](indexer/receipts/relocated-layout/architecture-handoff.log) from the extraction workspace. See the [Wasm reference evidence](wasm-reference/README.md#synthetic-wasm-handoff) for the synthetic consumer test.
