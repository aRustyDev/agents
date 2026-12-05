# Worker UTF-8 core Wasm boundary v1

The guest is an import-free Rust core module for `wasm32-unknown-unknown`. The Worker keeps the compiled `WebAssembly.Module` and creates one initialized instance per accepted request, using an empty import object. Instantiation runs any module start section. This fixture has no application init export. Each request keeps its own instance and offsets through any await. The contract version lives in the handoff. The guest does not expose a version function.

| Export | Wasm type | Contract |
| --- | --- | --- |
| `memory` | unshared wasm32 linear memory | Byte offsets address this instance's memory. |
| `allocate` | `(i32) -> i32` | Length is an unsigned byte count in 1–4096. Zero is failure. A nonzero result grants the caller one owned buffer. |
| `transform` | `(i32, i32, i32) -> i32` | Borrows the live input allocation for the call. Converts ASCII lowercase letters to uppercase, preserves other UTF-8 bytes, and preserves length. Zero means rejection with no output ownership transfer. A nonzero return grants the caller a separate owned buffer of the same byte length. Mode 0 is normal. Mode 1 grows memory by a page before producing output and rejects on failed growth. Mode 2 deliberately emits invalid UTF-8 for the local decoder test. |
| `release` | `(i32, i32) -> ()` | Returns one allocation to this instance's Rust allocator. Call exactly once per successful allocation using the original pointer and length. |
| `outstanding_allocations` | `() -> i32` | Local diagnostic count after cleanup. |

The host checks each offset and length against the current buffer and copies request bytes into a fresh view. After the guest call, it rereads `memory.buffer` before validating and opening the output view. It decodes synchronously with fatal UTF-8 into a host-owned string. A borrowed view expires before any operation that can grow or release the memory, including calls made after an await. An unshared fixed-length view can detach during growth. Offsets remain usable for their live allocations.

The Worker releases the output, if granted, and the input, if allocated, in `finally`, including after decoder failure. Guest rejection releases only the input. An allocation failure or guest trap maps to a host error. A runtime failure during release invalidates the request's instance, which is then discarded. The guest takes neither ownership of host memory nor responsibility for the caller's final release.

The consumer HTTP surface is `POST /transform`. Successful responses return `value`, `inputBytes`, `growthBytes`, `outstandingAllocations`, and `overlapObserved`. Invalid UTF-8 returns HTTP 422 and `guest_rejected_input`. Invalid output returns HTTP 500 and `guest_output_error`. Empty and oversized bodies return 400 and 413. The local test mode query `?mode=grow` maps to mode 1. The `?overlap=1` query pauses two requests after copying input and before invoking the guest.

The runtime scope is local workerd 1.20261129.1, Wrangler 4.170.0, compatibility date 2026-12-01, and no explicit compatibility flags.
