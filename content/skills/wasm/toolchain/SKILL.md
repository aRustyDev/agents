---
name: wasm-toolchain
description: Decide whether to keep an existing workload in JavaScript or port it to WebAssembly. Choose a compiler, target, and startup model when the implementation is still open and the choice depends on CPU, startup, binary size, or host capabilities.
---

# Decide whether to use Wasm

Use this workflow while the port or toolchain decision is open. For a comparison of compiled variants after implementation is chosen, use wasm-tuning when available.

Identify the workload, current implementation and measured bottleneck, deployment host and configuration, required libraries and capabilities, and who will maintain the boundary. Agree on correctness, startup, warm CPU and latency, shipped bytes, and maintenance constraints before ranking candidates. Use the [Workers log-scan comparison](docs/refs/cloudflare/hot-path-port.md) for a profile, matched request comparison, and decision gates. The [runnable log-scan fixture](assets/examples/worker-hot-path/README.md) includes local measurements and offline replay commands. Run those commands from a scratch copy of the shared example's parent skill.

Compare the realistic choices at the request boundary, including request decoding, copying, initialization, and response handling. Use the same inputs and oracle, and record first and warm observations separately. If an endpoint misses latency with little CPU time, isolate the slow phase before attributing it to the language.

| Option | What to check before choosing it |
| --- | --- |
| JavaScript baseline | Profile the deployed-shaped workload. Include the existing runtime, packaging, and maintenance costs. |
| [Standard Go](docs/refs/cloudflare/go-worker.md) | Check required packages and runtime features. Budget for the `js/wasm` binary, compiler-matched JS shim, and Go runtime startup. Declare how the host calls the guest and how the runtime exits or stays alive. |
| [TinyGo](docs/refs/cloudflare/tinygo-worker.md) | Compile the actual dependencies with the pinned release. Check supported language and runtime features, shipped shim and bytes, and command or reactor initialization. |
| [Rust](docs/refs/cloudflare/rust-module-worker.md) | Choose a core module and its explicit ABI or a release-matched binding generator. Budget for linear-memory copies, glue and initialization, and maintainers' Rust and ABI experience. |

Apply [host capability checks](docs/refs/wasm/design/host-boundaries.md) before comparing performance. Where a second host needs different imports, threads, SIMD, or host APIs, test that exact build there. Use [host and artifact selection](docs/refs/wasm/hosts.md) for a WASI command or component/WIT contract. Use [secondary toolchains](docs/refs/wasm/toolchains.md) when existing C/C++, Zig, or managed libraries make them realistic. Factor in the added toolchain and host-adapter maintenance.

## Decision and handoff

Give an **accept**, **reject**, or **defer** decision with the decisive threshold, observed value, workload identity, and versioned evidence. Accept a port when it produces correct results, satisfies the host and team constraints, and clears both the absolute budgets and the required gain over the baseline. On rejection, say whether the baseline meets its own budgets. Defer when a missing observation could change the outcome.

For an accepted port, give build the compiler version, target, core or component format, import/export contract, glue version, initialization and reuse policy, host configuration, and a smoke test with its expected output. For a deferred decision or a rejected port with a failing baseline, give tuning the exact metric, scope, matched control, sample plan, and threshold to revisit. Include the raw or reproducible inputs, baseline, and gate so the consumer can reproduce both a passing and a rejected decision. Label historical hosted data and fresh local runs with their own scopes.
