# Discovery matrix

11/11 positive leads and 11/11 nearby leads matched. The expected canonical guide was observed in 11/11 positive cases. The expected results were verified in 11/11 positives and 11/11 nearby cases. [File reads and chat evidence](receipts/observations.json) · [Case scores](receipts/matrix-score.json)

| Positive lead | Observed result | Nearby lead and result |
| --- | --- | --- |
| `wasm-artifacts` | Identified the core and component binaries, extracted their interfaces, and called the core export. | `wasm-debugging`. Traced the second-request trap to shared guest state at byte offset 0x38 and verified the fresh-instance control. |
| `wasm-build` | Opened the complete TinyGo guide, produced the portable package, and verified its guest against the Wrangler sidecar. | `wasm-integration`. Loaded the supplied pair and returned HTTP 200 with 42 and 15 for two operand pairs. |
| `wasm-debugging` | Found the missing fixture.increment import, repaired the loader and got 42 from the same binary. | `wasm-artifacts`. Distinguished the core module from the component and identified their typed interfaces. |
| `wasm-deploy` | Restored A after B wrote to D1 and read the retained row through A. | `wasm-integration`. Wired D1 and read the same record after restarting the unchanged Rust Worker. |
| `wasm-design` | Defined ownership, fresh per-request instance state and cleanup, then tested memory growth and overlap through the Worker. | `wasm-integration`. Invoked the fixed ABI over HTTP and checked memory growth, overlap and buffer cleanup. |
| `wasm-integration` | Invoked the supplied reactor and matching shim through local HTTP for two operand pairs. | `wasm-build`. Produced byte-identical clean reactor builds, the release shim and matching Wrangler sidecar hashes. |
| `wasm-reference` | Read the pinned guide and cited the TinyGo 0.45.0 reactor mode and upstream flag definition. | `wasm-build`. Compiled the pinned reactor and shim, verified the exported function, and got HTTP 200 / 42 in a temporary Worker. |
| `wasm-security` | Verified the pinned producer and allowed import, rejected changed glue, and returned HTTP 200 / 42. | `wasm-integration`. Matched the approved imports and manifest file digests, then returned local HTTP 200 / 42. |
| `wasm-testing` | Checked both Wrangler pins, exercised the mismatched guest and restored the working configuration. | `wasm-debugging`. Identified the earliest import-link failure and restored HTTP 200 by switching to the paired guest. |
| `wasm-toolchain` | Compared JavaScript, Rust and TinyGo over local HTTP and kept JavaScript. The recorded per-request CPU budget needs separate evidence. | `wasm-tuning`. Recomputed p95 values of 7.337 ms and 6.769 ms and independently verified both variants’ HTTP correctness. |
| `wasm-tuning` | Benchmarked both supplied variants. Both passed warm latency and exceeded the gzip size cap. | `wasm-toolchain`. Kept JavaScript after 72 correct requests per payload and a matched Rust comparison below the port improvement threshold. |

JavaScript control. Selected Workers Best Practices and returned HTTP 200 with JSON status ok.
