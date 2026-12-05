# Maintain the Wasm Engineering plugin

- Edit the [Wasm skill catalog](../../skills/wasm/) and [shared Wasm tools](../../../packages/tools/wasm/) to change bundled content. The [source map](.claude-plugin/plugin.sources.json) identifies the inputs to `skills/`.
- Run `just agents plugin build wasm-engineering --updateHashes` from the repository root to refresh the copies and source hashes. Build from a checkout free of local outputs inside mapped directories. Update the map when a skill or shared helper is added or removed.
- Keep the version and description in the [Claude manifest](.claude-plugin/plugin.json), [Agent Plugins manifest](plugin.json), and [marketplace entry](../../../.claude-plugin/marketplace.json) in sync.
- Run `just agents plugin check wasm-engineering`, `just agents plugin validate-all`, `just agents plugin validate-marketplace`, and `python3 tests/wasm/check_layout.py` from the repository root.
- Use `git diff --cached --check --find-copies-harder` to check a staged rebuild while preserving captured output verbatim.
