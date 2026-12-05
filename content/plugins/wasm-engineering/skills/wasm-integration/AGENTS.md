# Maintain wasm-integration

- Preserve the scope and routing boundaries in `SKILL.md`. Use the role prompts in `docs/reports/case.json` when changing discovery behavior.
- Keep relevant references and examples with this skill. Preserve source pins and document IDs when refreshing them. Update the reference index and backlinks when moving pages.
- Record the host, tool versions, fixture hashes, commands, and observed results in `docs/reports/`. Keep original receipts intact and use a fresh output directory for replays.
- Before shipping, run the skill and corpus validators and replay the affected cases from [the QA report](docs/reports/README.md).

Use `just --justfile packages/tools/wasm/justfile check wasm-integration` from the agents checkout for the shared corpus checks.

From this skill directory, run `just docs-build` to build the reference book or `just docs-serve` to preview it. Keep `docs/refs/SUMMARY.md` current as guides move.
