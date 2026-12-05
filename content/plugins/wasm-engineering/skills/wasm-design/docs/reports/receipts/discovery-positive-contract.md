# Rust Wasm buffer ABI v1

Use one Rust-allocated buffer and one Wasm instance per request. The guest owns the allocator and linear memory. The Worker holds the obligation to release the buffer once `allocate` succeeds. JavaScript views into it are temporary borrows. The Worker owns the HTTP input and the copy it sends as the HTTP response.

## Module and initialization

The artifact is a core `.wasm` module built from a Rust 1.100.1 `cdylib` for `wasm32-unknown-unknown`. It has zero imports and defines one unshared 32-bit linear memory at index 0. There is no start section or explicit initializer. Instantiation initializes an empty allocation slot.

Wrangler imports the artifact as a `WebAssembly.Module`. Cache that compiled module at module scope. After checking the HTTP body length, create a fresh `new WebAssembly.Instance(module, {})` for each request and verify `abi_version() === 1` before allocating. Keep the instance, memory, allocation tuple, and cleanup state in the request handler. [Wasm in JavaScript Workers](https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/)

| Export | Core Wasm type | Contract |
| --- | --- | --- |
| `memory` | unshared `memory32` | The guest's byte-addressed linear memory. |
| `abi_version` | `() -> i32` | Returns `1`. |
| `allocate` | `(i32 len) -> i32` | For `1 <= len <= 4096` and an empty slot, returns a nonzero offset to `len` zero-initialized bytes. Returns `0` if allocation fails, the length is invalid, or the slot is occupied. A zero return creates no release obligation. |
| `transform` | `(i32 ptr, i32 len) -> i32` | Uses the live allocation as input and output. `0` means success, `1` invalid UTF-8, `2` a mismatched or absent allocation, and `3` a failed explicit memory growth. The same allocation stays live for the Worker to release. |
| `release` | `(i32 ptr, i32 len) -> i32` | Frees the exact live allocation and clears the slot, returning `0`. An absent or mismatched allocation returns `2` without freeing anything. |

Treat pointers as unsigned 32-bit byte offsets. Normalize the JavaScript pointer result with `>>> 0` and reserve offset `0` as the sentinel. Lengths count bytes and are at most 4096. The layout is a contiguous, byte-aligned UTF-8 payload with no terminator or metadata. The guest validates the whole payload before changing it. It maps bytes `0x61`–`0x7a` to `0x41`–`0x5a` and preserves every other byte, including a UTF-8 BOM if present. The output starts at the same offset and has the same byte count. An ordinary error return leaves the payload unchanged.

Rust must use a fallible allocation path, such as `std::alloc::alloc_zeroed` with a null check. Record the actual allocation pointer and length. Check incoming tuples against that record before constructing a Rust slice or freeing memory, and use the pointer and layout from the record. A linear-memory bounds check alone cannot establish that an offset refers to a live allocation.

## Request lifetime

1. The Worker reads raw body bytes with a 4096-byte cap and rejects an empty or oversized body before instantiating. It allocates, then checks the returned range against the current `guest.memory.buffer` and copies the body into it. The request now owes one `release(ptr, len)`.
2. The request may pause before `transform`. It carries the instance and `(ptr, len)` across the pause. Borrow each view briefly and drop it before any `await` or guest call. The guest call is synchronous and has no host callbacks.
3. On `transform` success, get `guest.memory.buffer` again. For each view, use one fresh buffer snapshot and check `0 < ptr && ptr <= buffer.byteLength - len` with the validated `len` before constructing `new Uint8Array(buffer, ptr, len)`. Growth preserves the live allocation and its byte offset, while detaching the previous fixed-length JavaScript buffer and its views. Copy with `.slice()` before releasing the allocation. Use the resulting Worker-owned bytes to construct the success response. [WebAssembly JavaScript interface, Memory](https://webassembly.github.io/spec/js-api/#memories)
4. Call `release(ptr, len)` once in `finally` after any successful allocation while the instance is usable. This includes invalid UTF-8, growth refusal, and a Worker exception during the output copy. A Wasm trap or ABI violation such as an out-of-bounds pointer, mismatched tuple, or unknown status retires the instance. Drop it and all references to its memory without further guest calls. If `release` itself fails, retire the instance and report an internal error. The runtime reclaims an abandoned instance when it collects it.

Two overlapping requests can both hold a live allocation. Each allocation is identified by its instance as well as its offset and length. Even if A and B receive the same numeric offset, A's growth, writes, and release affect only A's instance. Each response can proceed as soon as its own copy and cleanup are complete. [Cloudflare Workers execution model](https://developers.cloudflare.com/workers/reference/how-workers-works/)

## HTTP outcomes

| Condition | Worker response | Cleanup |
| --- | --- | --- |
| Valid UTF-8 | `200` with exactly `len` copied bytes and `Content-Type: text/plain; charset=utf-8` | Release once before returning the response. |
| Empty or oversized input | `400 invalid_length` or `413 input_too_large` | No instance or allocation. |
| `allocate` returns `0` for a valid request | `503 allocation_failed` | No allocation to release. |
| `transform` returns `1` | `422 invalid_utf8` | Release once. |
| `transform` returns `3` | `503 memory_growth_failed` | Release once. |
| Host copy exception | `500 guest_failure` | Release the known live allocation once. |
| Trap or ABI violation | `500 guest_failure` | Discard the request instance. |

The Worker maps error codes to JSON bodies of the form `{"error":"invalid_utf8"}`. Guest offsets and runtime diagnostics stay internal.

## Verified handoff vectors

The TypeScript test consumer called the Rust ABI v1 core module in local workerd `1.20261129.1` using a Wrangler `4.170.0` dry-run bundle. The compatibility date was `2026-12-01` with `compatibility_flags: []`. The socket-free `workerd test` harness dispatched requests through a service binding. The growth and injected allocation-failure builds included a test-only `live_allocations()` counter.

| Probe | Observed outcome |
| --- | --- |
| `café 東京` | `200` with `CAFé 東京`, exactly 12 bytes (`43 41 46 c3 a9 20 e6 9d b1 e4 ba ac`). The forced-growth build added 65,536 bytes, detached the old view's backing buffer, and ended with one release and zero live allocations. |
| `ff` as a raw byte | `422 invalid_utf8`, one release, zero live allocations. |
| Injected allocation failure | `503 allocation_failed`, zero releases, zero live allocations. |
| Injected host copy failure | `500 guest_failure`, one release, zero live allocations. |
| Overlapping `alpha α` and `beta β` requests | Both held live allocations before either completed in one isolate. Both received offset `1114120` in their own instance and grew by 65,536 bytes. They returned `ALPHA α` and `BETA β`, with one release and zero live allocations each. |
| Size and byte preservation | The empty body returned `400`, 4097 bytes returned `413`, and a 4096-byte input beginning with a UTF-8 BOM preserved the BOM and byte count. |

The probe exercised a returned allocation-failure code by injection. Growth refusal and trap retirement are specified above and were outside this probe.
