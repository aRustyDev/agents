# WebAssembly QA

- [Wasm reference evidence](wasm-reference/README.md) contains lookup receipts, the Codex discovery cases, and a synthetic handoff adapter.
- [Indexer snapshot](indexer/fixtures.json) maps names to the relative paths of the preserved Document Search fixtures. The [SHA-256 manifest](indexer/SHA256SUMS) covers all 50 files. The [generation receipt](indexer/receipts/generation.json) and [relocated checker receipts](indexer/receipts/relocated-layout/checks.json) retain the original commands and paths for provenance.
- The [Wasm prompt pack](wasm-skill-prompts/README.md) includes the run guide and all eleven prompts. [Download the ZIP](wasm-skill-prompts.zip).

## Skill family

The [installed-skill acceptance rerun](family-discovery/2026-12-04-installed-family-rerun/README.md) replays the 24 published cases with and without the existing `wasm-engineering` skill eligible. The [per-case matrix](family-discovery/2026-12-04-installed-family-rerun/matrix.json) and [inventory comparison](family-discovery/2026-12-04-installed-family-rerun/comparison.json) record both groups.

The [family acceptance report](family/README.md) and [matrix](family/matrix.json) record the frozen candidates, first attempts, follow-up runs, JavaScript control, and TinyGo build-and-invoke case. The [23-chat follow-up matrix](family-discovery/2026-12-04-final/README.md) records a separate frozen run. The [24-chat rerun](family-discovery/2026-12-04-full-matrix-rerun/README.md) and [updated integration acceptance](wasm-integration/acceptance-10/README.md) include the JavaScript control and the TinyGo replay.

| Skill | QA |
| --- | --- |
| [wasm-artifacts](../../content/skills/wasm/wasm-artifacts/SKILL.md) | [Evidence](wasm-artifacts/README.md) |
| [wasm-build](../../content/skills/wasm/wasm-build/SKILL.md) | [Evidence](wasm-build/README.md) |
| [wasm-debugging](../../content/skills/wasm/wasm-debugging/SKILL.md) | [Evidence](wasm-debugging/README.md) |
| [wasm-deploy](../../content/skills/wasm/wasm-deploy/SKILL.md) | [Evidence](wasm-deploy/README.md) |
| [wasm-design](../../content/skills/wasm/wasm-design/SKILL.md) | [Evidence](wasm-design/README.md) |
| [wasm-integration](../../content/skills/wasm/wasm-integration/SKILL.md) | [Evidence](wasm-integration/README.md) |
| [wasm-reference](../../content/skills/wasm/wasm-reference/SKILL.md) | [Evidence](wasm-reference/README.md) |
| [wasm-security](../../content/skills/wasm/wasm-security/SKILL.md) | [Evidence](wasm-security/README.md) |
| [wasm-testing](../../content/skills/wasm/wasm-testing/SKILL.md) | [Evidence](wasm-testing/README.md) |
| [wasm-toolchain](../../content/skills/wasm/wasm-toolchain/SKILL.md) | [Evidence](wasm-toolchain/README.md) |
| [wasm-tuning](../../content/skills/wasm/wasm-tuning/SKILL.md) | [Evidence](wasm-tuning/README.md) |

The published skill entries use the sibling `wasm-engineering` corpus and examples. Keep that directory available when staging from this checkout. Historical receipts retain the original checkout and scratch paths. The recorded matrices describe the specific tested snapshots.

The public [signed replay fixture](../../content/skills/wasm/wasm-engineering/examples/worker-security/README.md#verify-a-signed-package-locally) uses a synthetic target and separate fixture certificates. The security QA receipts retain the outcomes and hashes from the original test.

## Verify from a checkout

Run these commands from the repository root. Keep the snapshot intact when making a private copy.

```sh
repo="$(git rev-parse --show-toplevel)"
scratch="$(mktemp -d)"
cp -R "$repo/tests/wasm/indexer" "$scratch/indexer"
(cd "$scratch/indexer" && shasum -a 256 -c SHA256SUMS)
uv run --with pyyaml python "$repo/tests/wasm/wasm-reference/check_reference.py"
```

Use the published decomposition and planning tools to replay the Indexer, manifest, and planning checks. If Playwright Chromium is missing, follow the [Indexer test guide](../../content/skills/microservice/microservice-decomposition/tests/indexer/test-guide.md).

```sh
decomposition="$repo/content/skills/microservice/microservice-decomposition"
planning="$repo/content/skills/microservice/microservice-planning"
v1="$scratch/indexer/v1/bundle"
refactor="$scratch/indexer/refactor/docs/microservices/architecture/refactor"
plan="$scratch/indexer/planning/docs/microservices/planning/plan"
(cd "$decomposition/tests/indexer" && uv run regression.py check "$v1")
python3 "$decomposition/scripts/validate_bundle.py" "$v1"
python3 "$planning/tests/check_handoff.py" "$plan" "$refactor/index.md"
```

The snapshot also includes the [original architecture handoff result](indexer/receipts/relocated-layout/architecture-handoff.log) from the extraction workspace. See the [Wasm reference evidence](wasm-reference/README.md#synthetic-wasm-handoff) for the synthetic consumer test.
