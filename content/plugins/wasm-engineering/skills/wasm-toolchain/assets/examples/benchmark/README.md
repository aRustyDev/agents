# Local Wasm and JavaScript benchmark

Install Node.js, Python 3, `wasm-tools` 1.264.0, and Binaryen 133 on macOS or Linux. The lockfile pins Wrangler 4.170.0 and workerd 1.20261129.1. The test machine used Node.js 26.14.0 and Python 3.9.6.

```sh
npm ci
npm run benchmark -- --output benchmark-receipt.json
```

Use `--wasm-tools /path/to/wasm-tools` and `--wasm-opt /path/to/wasm-opt` to choose executables. Omit `--output` to print the receipt. The runner accepts `--trials`, `--warmup`, and `--requests`; the defaults are 3, 10, and 100. The benchmark stops on a missing dependency, invalid Wasm, startup timeout, or result mismatch.

Each variant computes one million iterations of the same wrapping 32-bit checksum. Every request must return HTTP 200 with `2721050389`. The raw module is assembled without custom sections, and the second module is built from that artifact with `wasm-opt -O3`. The receipt records both Wasm sizes and the emitted Wrangler `.js` and `.wasm` bundle bytes for each variant.

Each trial starts a fresh local Wrangler process. The client records startup to readiness and the first HTTP response separately. After ten warmup requests it measures 100 sequential requests on a persistent HTTP connection. The runner rotates variant order across trials and records medians. Timing includes the client and runtime overhead of local HTTP. Readiness and isolate initialization can occur at different points in the startup and first-request measurements.

| Variant | Wasm bytes | Wrangler bundle bytes | First request, median ms | Warm requests/s, median |
| --- | ---: | ---: | ---: | ---: |
| JavaScript | — | 729 | 14.64 | 137.37 |
| Raw Wasm | 95 | 737 | 10.61 | 290.04 |
| Optimized Wasm | 90 | 768 | 15.23 | 276.29 |

The table describes the checked-in receipt for one macOS arm64 run. Reruns write their measurements to the selected output file.
