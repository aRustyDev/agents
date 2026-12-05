---
name: wasm-design
description: Design or revise a WebAssembly ABI or WIT interface contract. Use when the host and guest still need to agree on imports, exports, types, byte representation, buffer ownership, memory growth, overlapping calls, resource lifetime, or a compatible provider and consumer world.
---

# Design a Wasm boundary

Deliver a versioned contract both sides can implement. Name the host, compiler and target, binary format, exact imports and exports, initialization order, and state lifetime. For requests to connect a loader or prove a host request against an agreed boundary, use the host-integration workflow.

- For a core module, start with [ABI and linear memory](docs/refs/wasm/design/abi-memory.md). Define pointer and length widths, byte units, encoding, bounds, and the error representation. Assign the allocator and exactly one release obligation to each owned buffer on every return path. State which views are borrowed, when to reacquire them from the current memory, and when to copy or decode into host-owned storage. Define how simultaneous requests keep instances, offsets, and cleanup independent or how shared access is serialized.
- For a TypeScript Worker and Rust core module, follow the [Workers ABI guide](docs/refs/cloudflare/worker-abi.md) and [buffer fixture](assets/examples/worker-abi/README.md). Check the handoff with forced memory growth or overlapping calls. Verify the returned bytes, an error response, and release of every allocation. Record the local runtime, compatibility date, and flags.
- For a component, follow the [composition guide](docs/refs/wasm/component-compose.md) and inspect the [fixture world](assets/examples/secondary-hosts/composition/world.wit). Name the package version, world, typed imports and exports, and the adapter or composition step. For resources, specify owned and borrowed handles and who drops them. Inspect the composed world, invoke an export on the supported host, and require a deliberately incompatible provider to fail for the named interface or type.

Hand the contract, artifact version, one successful vector, and one rejected vector to the consumer. Have the consumer run both and report who initializes, allocates, and releases on each path. Record the observed diagnostics and qualify results to the exact tested host and binary format.
