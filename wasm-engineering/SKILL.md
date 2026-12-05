---
name: wasm-engineering
description: Engineer WebAssembly for Cloudflare Workers, including Rust Worker restarts with persistent D1 records and release rollback after D1 writes. Build, integrate, inspect, debug, or benchmark complete Rust Workers and Go, TinyGo, or Rust modules called from JavaScript or TypeScript Workers. Also use for Wasm targets, ABI, imports, glue, WASI, and component/WIT on browser, Node.js, Deno, Bun, and Wasmtime.
---

# WASM Engineering

Identify the compiler and version, target, binary format, host, and task first. For Workers, read the Wrangler configuration and lockfile for the runtime version, compatibility date, flags, and module rules. Scope each compatibility claim to that combination and indicate whether you reproduced it locally or found it in the host's documentation.

## Cloudflare Workers

- For standard Go called from a Worker, use the [Go module workflow](docs/refs/cloudflare/go-worker.md). Match the compiler's JavaScript glue and check the Go runtime lifecycle before calling an export.
- For TinyGo called from a Worker, use the [TinyGo module workflow](docs/refs/cloudflare/tinygo-worker.md). Choose command or reactor startup based on how the Worker calls the export.
- For a Rust library called from TypeScript, use the [Rust module workflow](docs/refs/cloudflare/rust-module-worker.md). Match the Rust binding generator to the crate, inspect the generated loader, and pass Wrangler's compiled module to it.
- For a Worker whose handler is in Rust, use the [complete Rust Worker workflow](docs/refs/cloudflare/rust-worker.md). Check the generated worker-build entry point and Wrangler's custom build.
- Before changing Wrangler or module registry settings, use the [compatibility regression workflow](docs/refs/cloudflare/compatibility-upgrades.md).
- When the Worker version stays fixed, use the [Rust Worker D1 persistence workflow](docs/refs/cloudflare/rust-worker-d1.md) to write a record, restart the local Worker with the same state directory, and read it back.
- When shipping, diagnosing, or rolling back a Wasm Worker release, use the [release, rollback, and observability workflow](docs/refs/cloudflare/release-and-observe.md). For a generated Rust Worker whose newer release wrote to D1, the local rehearsal restores the earlier Worker and checks that it can read the newer record.

Both D1 guides include runnable Rust Worker fixtures with Wrangler configuration for a rehearsal in an empty workspace.

Build a minimal export or handler first. Inspect actual imports and exports, verify the generated bundle, and make a request against the pinned local runtime. Keep the compiled Wasm module, its host import object, and its initialized instance distinct when diagnosing startup or repeated requests.

## Diagnose and measure

- For an invalid binary, an unresolved import, or a mismatch between browser/WASI glue and Workers, use [binary and import diagnosis](docs/refs/guides/diagnose.md).
- For strings, buffers, instances, callbacks, or cross-language ownership, use [ABI and linear memory](docs/refs/wasm/design/abi-memory.md).
- For a Workers buffer handoff with memory growth or request overlap, use the [Workers ABI example](docs/refs/cloudflare/worker-abi.md).
- For import policy, bounded guest input, packaged artifact hashes, or CI provenance for the source revision, upstream inputs and shipped JS, glue and Wasm, use the [guest capability and provenance workflow](docs/refs/cloudflare/guest-capabilities.md).
- For SIMD, threads, capabilities, and use-case feasibility, use [host boundaries](docs/refs/wasm/design/host-boundaries.md).
- For size, startup, profiling, or throughput, use [local measurement](docs/refs/guides/measure.md). Compare correctness and a JavaScript baseline, and record the actual workload and environment with each result.
- To decide whether a JavaScript hot path belongs in Wasm, use the [profile and port workflow](docs/refs/cloudflare/hot-path-port.md).

## Other hosts and tools

Use the [host guide](docs/refs/wasm/hosts.md) for browser, Node.js, Deno, Bun, WASI, or component/WIT questions. Use the [secondary toolchains](docs/refs/wasm/toolchains.md) guide for C/C++, Zig, AssemblyScript, Python, and .NET. For the runnable checks and reference maintenance, see [tool interfaces](docs/refs/wasm/tools/maintenance.md).

- For browser streaming, shared-memory fallback, or Bun asset loading, run the [browser and Bun core-module checks](docs/refs/wasm/browser-bun.md).
- For a standalone WASI Preview 1 core command, use [Wasmtime command verification](docs/refs/wasm/wasmtime-preview1.md).
- For WIT provider and consumer interfaces, use [component composition and host verification](docs/refs/wasm/component-compose.md).

Use the project’s normal Worker workflow for a JavaScript-only task with no Wasm artifact or Wasm decision.
