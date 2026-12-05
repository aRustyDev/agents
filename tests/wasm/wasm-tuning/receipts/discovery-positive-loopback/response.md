**Neither Rust Wasm variant meets both budgets.** Both pass the 20 ms warm p95 limit on both payloads. The raw build exceeds the 1,350-byte gzip budget by 411 bytes, and the Binaryen-optimized build exceeds it by 588 bytes.

| Variant | Wasm bytes | Emitted bundle bytes | Gzipped bundle | `tiny.txt` warm p95 | `batch.txt` warm p95 |
|---|---:|---:|---:|---:|---:|
| Raw Rust Wasm | 577 | 3,779 | 1,761 B · Fail | 2.11 ms · Pass | 7.09 ms · Pass |
| Binaryen `-O3` | 845 | 4,083 | 1,938 B · Fail | 2.07 ms · Pass | 6.01 ms · Pass |

The optimized build’s batch p95 was 1.08 ms lower, and its compressed bundle was 177 bytes larger. Bundle size sums the separately gzipped JavaScript and Wasm files at level 9.

I tested the supplied binaries through local Wrangler/workerd over loopback HTTP, with 72 warm samples per payload per variant. Every timed response matched the expected counts of 4 and 1,025, and both exact dry-run bundles passed the edge-case checks. [Raw samples, bundle hashes, and verification results](/private/tmp/wasm-tuning-loopback.gG8qrhQh/chat-positive/wasm-benchmark-results.json)
