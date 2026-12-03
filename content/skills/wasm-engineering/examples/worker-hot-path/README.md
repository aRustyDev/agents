# Profile and port a Workers log scan

Use Rust 1.100.1 with `wasm32-unknown-unknown`, Node.js, npm, `wasm-tools` 1.264.0, and Binaryen 133. This example reuses the [existing benchmark's Wrangler and workerd pins](../benchmark/README.md) and the [ABI example's boundary helpers](../worker-abi/README.md).

From the skill root, run:

```sh
python3 tools/worker_p1.py hot-path .cache/p1-receipts --install
```

Set `WASM_TOOLS` or `WASM_OPT` to an executable path when needed. The runner captures `hot-path-baseline.cpuprofile` from the loopback Worker inspector and requires a sample in `countMatchingLines`. Open the capture in DevTools to inspect the baseline.

The workload counts lines with the exact byte prefix `WARN `. Both payload sizes contain multibyte UTF-8 and omit the final newline. The runner also checks empty input, near-miss prefixes, and an unterminated matching line. It compares the TypeScript implementation, raw Rust Wasm, and the same binary processed with Binaryen.

Timing starts at the loopback client and includes body processing, the Wasm instance and copy where used, and response parsing. Each variant and batch size gets three fresh-process trials, five warmups, and 24 warm samples per trial. The receipt includes first-request median, warm p50 and p95, throughput, packaged JavaScript and Wasm bytes, and the import, export, and custom-section inventory. The sample budget allows 8 KiB of extra bundle bytes, requires a 10% reduction in large-batch warm p95, and allows 20% small-batch p95 overhead. Missing that budget is a valid benchmark outcome.
