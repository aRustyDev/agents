---
name: wasm-engineering
description: Build, integrate, inspect, debug, or benchmark WebAssembly for Cloudflare Workers, including Go or TinyGo and Rust modules called from JavaScript or TypeScript, and complete Rust Workers. Also use for Wasm target, ABI, imports, glue, WASI, and component/WIT decisions on browser, Node.js, and standalone hosts.
---

# WASM Engineering

Identify the compiler and version, target, binary format, host, and task first. For Workers, read the Wrangler configuration and lockfile for the runtime version, compatibility date, flags, and module rules. Scope each compatibility claim to that combination and indicate whether you reproduced it locally or found it in the host's documentation.

## Cloudflare Workers

- For standard Go called from a Worker, use the [Go module workflow](docs/refs/cloudflare/go-worker.md). Match the compiler's JavaScript glue and check the Go runtime lifecycle before calling an export.
- For TinyGo called from a Worker, use the [TinyGo module workflow](docs/refs/cloudflare/tinygo-worker.md). Choose command or reactor startup based on how the Worker calls the export.
- For a Rust library called from TypeScript, use the [Rust module workflow](docs/refs/cloudflare/rust-module-worker.md). Match the Rust binding generator to the crate, inspect the generated loader, and pass Wrangler's compiled module to it.
- For a Worker whose handler is in Rust, use the [complete Rust Worker workflow](docs/refs/cloudflare/rust-worker.md). Check the generated worker-build entry point and Wrangler's custom build.

Build a minimal export or handler first. Inspect actual imports and exports, verify the generated bundle, and make a request against the pinned local runtime. Keep the compiled Wasm module, its host import object, and its initialized instance distinct when diagnosing startup or repeated requests.

## Diagnose and measure

- For an invalid binary, an unresolved import, or a mismatch between browser/WASI glue and Workers, use [binary and import diagnosis](docs/refs/guides/diagnose.md).
- For strings, buffers, instances, callbacks, or cross-language ownership, use [ABI and linear memory](docs/refs/wasm/design/abi-memory.md).
- For SIMD, threads, capabilities, and use-case feasibility, use [host boundaries](docs/refs/wasm/design/host-boundaries.md).
- For size, startup, profiling, or throughput, use [local measurement](docs/refs/guides/measure.md). Compare correctness and a JavaScript baseline, and record the actual workload and environment with each result.

## Other hosts and tools

Use the [host guide](docs/refs/wasm/hosts.md) for browser, Node.js, Deno, Bun, WASI, or component/WIT questions. Use the [secondary toolchains](docs/refs/wasm/toolchains.md) guide for C/C++, Zig, AssemblyScript, Python, and .NET. For the runnable checks and reference maintenance, see [tool interfaces](docs/refs/wasm/tools/maintenance.md).

Use the project’s normal Worker workflow for a JavaScript-only task with no Wasm artifact or Wasm decision.
