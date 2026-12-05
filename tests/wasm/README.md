# WebAssembly QA

- [Wasm reference evidence](../../content/skills/wasm/reference/docs/reports/README.md) contains lookup receipts, the Codex discovery cases, and a synthetic handoff adapter.
- [Indexer snapshot](indexer/fixtures.json) maps names to the relative paths of the preserved Document Search fixtures. The [SHA-256 manifest](indexer/SHA256SUMS) covers all 50 files. The [generation receipt](indexer/receipts/generation.json) and [relocated checker receipts](indexer/receipts/relocated-layout/checks.json) retain the original commands and paths for provenance.
- The [Wasm prompt pack](wasm-skill-prompts/README.md) includes the run guide and all eleven prompts. [Download the ZIP](wasm-skill-prompts.zip).

## Skill family

The [post-split acceptance](family-discovery/2026-12-05-split/README.md) covers clean-checkout discovery, standalone installs, the 24-case matrix, and the live TinyGo handoff after retiring the umbrella.

The [normal-profile rerun matrix](family-discovery/2026-12-05-normal-profile-rerun/matrix.json) records 24 matches with all required guides read after removing the user-installed Wasm copies. The [control evidence](family-discovery/2026-12-05-normal-profile-rerun/controls.json) records HTTP 200 for both the JavaScript health route and the TinyGo call that returned `42`.

The [installed-skill acceptance rerun](family-discovery/2026-12-04-installed-family-rerun/README.md) replays the 24 published cases with and without the existing `wasm-engineering` skill eligible. The [per-case matrix](family-discovery/2026-12-04-installed-family-rerun/matrix.json) and [inventory comparison](family-discovery/2026-12-04-installed-family-rerun/comparison.json) record both groups.

The [family acceptance report](family/README.md) and [matrix](family/matrix.json) record the frozen candidates, first attempts, follow-up runs, JavaScript control, and TinyGo build-and-invoke case. The [23-chat follow-up matrix](family-discovery/2026-12-04-final/README.md) records a separate frozen run. The [24-chat rerun](family-discovery/2026-12-04-full-matrix-rerun/README.md) and [updated integration acceptance](../../content/skills/wasm/integration/docs/reports/acceptance-10/README.md) include the JavaScript control and the TinyGo replay.

| Skill | QA |
| --- | --- |
| [wasm-artifacts](../../content/skills/wasm/artifacts/SKILL.md) | [Evidence](../../content/skills/wasm/artifacts/docs/reports/README.md) |
| [wasm-build](../../content/skills/wasm/build/SKILL.md) | [Evidence](../../content/skills/wasm/build/docs/reports/README.md) |
| [wasm-debugging](../../content/skills/wasm/debugging/SKILL.md) | [Evidence](../../content/skills/wasm/debugging/docs/reports/README.md) |
| [wasm-deploy](../../content/skills/wasm/deploy/SKILL.md) | [Evidence](../../content/skills/wasm/deploy/docs/reports/README.md) |
| [wasm-design](../../content/skills/wasm/design/SKILL.md) | [Evidence](../../content/skills/wasm/design/docs/reports/README.md) |
| [wasm-integration](../../content/skills/wasm/integration/SKILL.md) | [Evidence](../../content/skills/wasm/integration/docs/reports/README.md) |
| [wasm-reference](../../content/skills/wasm/reference/SKILL.md) | [Evidence](../../content/skills/wasm/reference/docs/reports/README.md) |
| [wasm-security](../../content/skills/wasm/security/SKILL.md) | [Evidence](../../content/skills/wasm/security/docs/reports/README.md) |
| [wasm-testing](../../content/skills/wasm/testing/SKILL.md) | [Evidence](../../content/skills/wasm/testing/docs/reports/README.md) |
| [wasm-toolchain](../../content/skills/wasm/toolchain/SKILL.md) | [Evidence](../../content/skills/wasm/toolchain/docs/reports/README.md) |
| [wasm-tuning](../../content/skills/wasm/tuning/SKILL.md) | [Evidence](../../content/skills/wasm/tuning/docs/reports/README.md) |

Each Wasm skill contains its own references, examples, and QA. See the [shared Wasm tools](../../packages/tools/wasm/README.md) to assemble an installable standalone copy. The [adopted baseline](family-discovery/2026-12-04-all-three-routing-fixes/README.md) records the routing fixes carried into the split. Historical receipts retain the original checkout and scratch paths.

The public [signed replay fixture](../../content/skills/wasm/security/assets/examples/worker-security/README.md#verify-a-signed-package-locally) uses a synthetic target and separate fixture certificates. The security QA receipts retain the outcomes and hashes from the original test.

## Verify from a checkout

Run `python3 tests/wasm/check_layout.py` to check discovery targets and
standalone exports. With mdBook on PATH, it also builds all eleven exported
books and verifies that their example links resolve to rendered pages.

Run these commands from the repository root. Keep the snapshot intact when making a private copy.

```sh
repo="$(git rev-parse --show-toplevel)"
scratch="$(mktemp -d)"
cp -R "$repo/tests/wasm/indexer" "$scratch/indexer"
(cd "$scratch/indexer" && shasum -a 256 -c SHA256SUMS)
uv run --with pyyaml python "$repo/content/skills/wasm/reference/docs/reports/check_reference.py"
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

The snapshot also includes the [original architecture handoff result](indexer/receipts/relocated-layout/architecture-handoff.log) from the extraction workspace. See the [Wasm reference evidence](../../content/skills/wasm/reference/docs/reports/README.md#synthetic-wasm-handoff) for the synthetic consumer test.
