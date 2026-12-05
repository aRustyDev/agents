---
name: wasm-build
description: Compile, link, and package WebAssembly from source for a specified host. Use for reproducible Wasm builds, target and linker settings, matching JavaScript glue, Wrangler dry-run bundles, or a verified package to hand to an integration team.
---

# Build and package WebAssembly

Produce the files the intended host consumes and a receipt scoped to the compiler, target, binary format, bundler, and host versions. For a request whose outcome is to wire an existing package into a caller and get a live response, use the integration workflow.

## Choose the build path

- Standard Go for a TypeScript Worker uses `GOOS=js GOARCH=wasm go build -trimpath` and `lib/wasm/wasm_exec.js` from that Go installation. Ship the TypeScript entry, shim, and core module. The [Go fixture](assets/examples/go/README.md) calls `add` through the `fixture.invoke` host import while `go.run(instance)` is active. The Go shim owns startup through `run`. [Standard Go Worker guide](docs/refs/cloudflare/go-worker.md)
- For TinyGo in a TypeScript Worker, open the [TinyGo Worker guide](docs/refs/cloudflare/tinygo-worker.md) before choosing the compiler flags, build mode, and matching shim. Use the [TinyGo fixture](assets/examples/tinygo/README.md) for the build script and host call. Check that a reactor exposes `_initialize` and the caller's exports, and record how the pinned shim initializes it.
- A Rust library for TypeScript uses a locked release build of a `cdylib` for `wasm32-unknown-unknown` and the CLI version matching the Cargo-locked `wasm-bindgen` crate. In the [Rust library fixture](assets/examples/rust-module/README.md), `--target web` generates `arithmetic.js` and `arithmetic_bg.wasm`. Pass Wrangler's statically imported module to `init({ module_or_path: module })` before calling `add`. Inspect the loader for guest startup and any import setup. [Rust library Worker guide](docs/refs/cloudflare/rust-module-worker.md)
- A Rust-authored Worker uses the locked `workers-rs` crate and matching `worker-build` and bindings toolchain. In the [Rust Worker fixture](assets/examples/rust-worker/README.md), the custom build emits `build/index.js` and `build/index_bg.wasm`; the generated entry owns the source-phase Wasm import and dispatch to the Rust fetch handler. Inspect that output and the configured `main` before packaging. [Rust-authored Worker guide](docs/refs/cloudflare/rust-worker.md)

## Verify and hand off

1. Read the project scripts, compiler pins, dependency locks, Wrangler entry, custom build, and module rules. Record the source revision or input digests, exact commands, target, core module or component format, host, compatibility date and flags, and tool versions. Use the project's pinned tools and clean output directories.
2. Validate the emitted binary. Inspect its import modules, names and types, startup export, and required export signatures. Inspect the caller or generated entry for the initialization sequence. Pair it with the glue from this build or compiler release.
3. For Workers, run project-local Wrangler with `deploy --dry-run --outdir <empty-dir>`. Follow imports from the emitted entry to the actual Wasm sidecar and compare its bytes with the compiled or binding-processed input to Wrangler. Record sizes and SHA-256 for shipped JS and Wasm, plus the standalone glue digest when Wrangler inlines it. Classify source maps, build declarations, and packaging metadata according to what the selected host consumes.
4. For repeatability, rebuild with the same inputs in a second clean directory and compare raw hashes. Investigate differing sections or paths in generated metadata. Report normalized bundle equality, interface equality, and observed behavior only when checked, with any normalization stated explicitly. [Compatibility upgrade guide](docs/refs/cloudflare/compatibility-upgrades.md)
5. Give the consumer relative paths to the package and glue, file sizes and digests, the import and typed export inventory, and initialization order. Verify the package from a separate directory. Require missing or changed inputs to fail preflight before the guest is initialized.
