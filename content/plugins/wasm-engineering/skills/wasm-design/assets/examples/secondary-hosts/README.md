# Secondary WebAssembly hosts

The suite checks a core module in Chromium and Bun, a Preview 1 command in Wasmtime, and one WIT composition in Wasmtime and in Node.js via jco. All inputs are local WAT or WIT. The runner builds in a disposable directory and writes one JSON receipt per passed lane.

## Prerequisites

Use Python 3, Node.js 26.14.0, and [wasm-tools 1.264.0](https://github.com/bytecodealliance/wasm-tools/releases/tag/v1.264.0). Put [Bun 1.4.5](https://github.com/oven-sh/bun/releases/tag/bun-v1.4.5), [Wasmtime 51.0.0](https://github.com/bytecodealliance/wasmtime/releases/tag/v51.0.0), and [WAC 0.12.0](https://github.com/bytecodealliance/wac/releases/tag/v0.12.0) on `PATH`. Set `BROWSER_BIN` to a Chromium-family executable. The recorded browser was Chrome Dev 160.0.8171.0 on macOS arm64. The package lock pins jco 1.43.0 and Playwright Core 1.65.2.

From the agents checkout, run:

```sh
npm ci --ignore-scripts --prefix examples/secondary-hosts
export BROWSER_BIN=/absolute/path/to/chromium
just skill::secondary-hosts
```

Run a single lane with `python3 packages/tools/wasm/secondary_hosts.py <lane> .cache/secondary-host-receipts`. Browser needs permission to launch Chromium and bind a temporary loopback server. Bun and Preview 1 can run without installing the example's npm dependencies. Use an empty receipt directory for a new review because a failed run does not replace old receipts. Errors exit nonzero and print the failing diagnostic.

| Lane | Input and expected result |
| --- | --- |
| `browser` | Stream the import-bearing core module on loopback. The isolated page gets shared memory; the fallback page runs a regular core module. Both report `application/wasm` and return `42`. |
| `bun` | Run a source-level asset import, then build and run the bundle with `--target=bun`. Both return `42`. The emitted hashed Wasm sidecar has the source binary's exact bytes. |
| `wasmtime-preview1` | Inspect the `wasi_snapshot_preview1.sched_yield` import and the `_start` command export. Wasmtime exits `0` with empty output and zero preopens. |
| `component-compose` | Resolve the provider's `s32` interface and make `answer(20)` return `42` in both hosts. The valid composed world has zero imports. WAC must reject the `s64` provider. jco emits ESM and core Wasm sidecars. |

See the [scope and observed versions](https://github.com/aRustyDev/agents/blob/96b9de3204d0a3f2724ea0995a79b25b2bd436b4/wasm-engineering/reports/README.md#secondary-hosts-p2-acceptance) and the [host guide](../../../docs/refs/wasm/hosts.md).
