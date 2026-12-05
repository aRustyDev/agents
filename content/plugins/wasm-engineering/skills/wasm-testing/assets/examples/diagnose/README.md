# Diagnose a Wasm binary and its imports

This fixture tests binary validation, missing imports, and command startup using wasm-tools 1.264.0 and the Node.js Wasm API. The two WAT files are self-contained test inputs. The script assembles binaries in a temporary directory and removes them after the run.

## Run the checks

Install [wasm-tools 1.264.0](https://github.com/bytecodealliance/wasm-tools/releases/tag/v1.264.0) and use Node.js 26.14.0 to reproduce the recorded diagnostics. From the skill folder, run the fixture with `wasm-tools` on `PATH` or set `WASM_TOOLS` to its executable path.

```sh
node examples/diagnose/run.mjs
```

The command prints a versioned JSON receipt and exits nonzero if a check fails. Node may report its experimental WASI API warning on standard error.

| Test | Expected observation |
| --- | --- |
| Core module with `fixture.increment` missing | Validation succeeds and instantiation throws a `LinkError` naming `fixture` and `increment`. |
| Core module with the matching callable | `answer()` returns `42`. |
| WASI Preview 1 command with `sched_yield` missing | Validation succeeds and instantiation throws a `LinkError` naming `wasi_snapshot_preview1` and `sched_yield`. |
| Same command with Node's Preview 1 imports | Command startup returns exit status `0`. |
| Truncated type-section payload | `wasm-tools validate` exits `1` with an unexpected end-of-file at `0xa`. Node throws `CompileError`. |

See [the recorded run](receipt.json) for the complete import and export inventory, exact messages, and runtime version. The JavaScript diagnostics come from local Node.js. For a Worker, inspect Wrangler's emitted Wasm module and run the same import-contract check against the pinned Workers runtime.
