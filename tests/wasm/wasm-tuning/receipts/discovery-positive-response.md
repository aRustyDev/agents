**Neither build meets both budgets.** Raw is the smaller build, but its emitted package is 411 bytes over the 1,350-byte gzip limit. Optimized is 588 bytes over.

| Build | Wasm module | Emitted JS + Wasm | Gzip total | Tiny warm p95* | Batch warm p95* |
|---|---:|---:|---:|---:|---:|
| Raw | 577 B | 3,779 B | 1,761 B | 1.38 ms | 1.87 ms |
| Optimized | 845 B | 4,083 B | 1,938 B | 1.38 ms | 1.72 ms |

\* The sandbox blocked Wrangler’s TCP loopback listener, so the **20 ms warm latency gate remains unverified**. The table shows in-process workerd HTTP timings from 72 warm requests per build and payload. The batch difference was smaller than the trial-to-trial spread.

Both exact emitted bundles returned the expected counts of 4 for `tiny.txt` and 1,025 for `batch.txt` and passed the edge-case checks. [Raw samples, package hashes, and correctness results](/private/tmp/wasm-tuning-chats.1v6spQGN/chat-positive/wasm-benchmark-results.json)
