# Shared Wasm tools

The eleven Wasm skills own their guides, examples, and QA. This package owns
the reusable commands that build, inspect, or verify those inputs.

## Package and install a skill

From an agents checkout, assemble the skill into a fresh output directory.

```sh
output="$(mktemp -d)"
python3 packages/tools/wasm/package_skill.py wasm-security "$output"
agents add skill "$output/wasm-security"
```

The assembled folder is also suitable for direct Codex installation. The
packager includes the mdBook example preprocessor and the verifier dependencies
needed by skills that carry the public signed package. Installed scripts are
under `tools/shared/`. From the repository, use the original scripts in this
package.

To render a skill's reference book with its linked examples, run
`just docs-build` or `just docs-serve` from the skill directory with mdBook and
Python 3 on your PATH. This works in the checkout and in a standalone package.

## Verify a corpus

Use a new receipt directory for each run. These commands take the skill root
through `WASM_SKILL_ROOT`, defaulting to `wasm-reference` in a checkout. The
official validator is checked against its recorded commit and SHA-256.
Run `official_okf.py --fetch` once to cache that validator, or set
`OKF_VALIDATOR` to a verified copy.

```sh
export WASM_SKILL_ROOT="$PWD/content/skills/wasm/reference"
output="$(mktemp -d)"
uv run --project packages/tools/wasm --locked python packages/tools/wasm/official_okf.py --output "$output/okf.json"
uv run --project packages/tools/wasm --locked python packages/tools/wasm/corpus.py validate --output "$output"
```

`corpus.py graph` uses the fingerprinted `LORE_OKF_ROOT` environment.
`serving.py OUTPUT` probes that skill's local OpenLore docset.
`retrieval.py MODEL OUTPUT` checks retrieval against that same skill with a
pinned QMD model. Each command writes a separate receipt. When changing a
guide, run `corpus.py metadata` and `corpus.py backlinks` against its owning
skill, then check the other copies if the guide appears in multiple roles.
