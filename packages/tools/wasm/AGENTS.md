# Maintain the shared Wasm tools

- Keep the command interfaces, input pins, and receipt formats stable. Resolve example inputs from the owning skill, or set `WASM_SKILL_ROOT` for a staged fixture.
- Add shared tools to the packaging allowlist only when the installed workflow calls them. Verify the exported dependency set against the public signed-package fixture.
- Run demonstration replays in a disposable directory. Preserve the original receipts and include toolchain versions and artifact hashes in new results.
