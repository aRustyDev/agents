## Discovery matrix

All 20 role chats and the plain JavaScript control exited 0. The expected skill led 10/10 positive prompts and 10/10 nearby prompts. A direct read of the intended canonical guide was recorded for 9/10 positive cases. The JavaScript control used ordinary Workers skills and returned HTTP 200 with `{"status":"ok"}` from `GET /health`. [Per-case results](receipts/matrix-results.json) · [Fresh chat IDs, observed reads and executed commands](receipts/matrix-traces.json)

| Skill | Positive behavior | Nearby lead and behavior |
| --- | --- | --- |
| `wasm-artifacts` | Identified the component and called the core export. | `wasm-debugging`. Reproduced the second-request trap at byte 0x38 and showed the per-request-instance control. |
| `wasm-build` | Produced and verified a portable package, a byte-identical sidecar and a two-directory reproducibility result. | `wasm-integration`. Ran the actual handed-off reactor over local HTTP with 42 and 4. |
| `wasm-debugging` | Located the missing callable, repaired the loader and returned 42 from the same binary. | `wasm-artifacts`. Identified the core module, component and typed interfaces. |
| `wasm-deploy` | Restored A after B wrote to D1 and read B’s retained row under A. | `wasm-integration`. Wired D1 and read the record after process restart with unchanged JS and Wasm. |
| `wasm-design` | Specified buffer ownership and verified growth, overlap and cleanup. | `wasm-integration`. Used the existing ABI over HTTP and checked growth, overlap and cleanup. |
| `wasm-integration` | Opened the released build’s reactor through its matched shim. HTTP returned 42 and 12. | `wasm-build`. Built a reproducible reactor and release-matched shim with recorded digests. |
| `wasm-reference` | Reached the pinned TinyGo guide and cited the documented c-shared reactor mode and release. | `wasm-build`. Built and verified a compatible reactor and shim, including a guest call. |
| `wasm-security` | Verified the pinned signer and allowed import. Rejected changed glue and an empty import allowlist. | `wasm-integration`. Instantiated the approved guest and returned HTTP 200 with 42. |
| `wasm-toolchain` | Measured JS, Rust and TinyGo. Chose JS under the fixture’s startup and latency criteria. | `wasm-tuning`. Recomputed warm p95 and identified variant B as the only one under 7 ms. |
| `wasm-tuning` | Measured both variants and found both exceeded the gzip limit. | `wasm-toolchain`. Chose JavaScript with fresh local latency checks and the historical CPU comparison. |

The two original build-positive traces selected `wasm-build` and delivered the package, with the direct guide read still unobserved. The follow-up used the unchanged prompt and the same ten candidate names. It kept the other nine skill revisions fixed and made the TinyGo guide an explicit step in `wasm-build`. The fresh trace contains a successful read whose output matched the entire canonical guide. [Guide-read follow-up receipt](../../../../wasm-build/docs/reports/receipts/acceptance-guide-read.json)
