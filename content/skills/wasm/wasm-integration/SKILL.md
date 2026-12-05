---
name: wasm-integration
description: Deliver a live Wasm call or HTTP response through the intended host, including building a guest when needed. Use this skill alone for local D1 binding and persistence checks across a process restart of an unchanged Rust Worker. Also use for Go, TinyGo, or Rust in Cloudflare Workers and for browser, Node.js, and WASI hosts.
---

# Integrate WebAssembly with its host

Start with the requested host call and its expected result. Identify the entry point, compiler and version, target, and binary format. For Workers, inspect the Wrangler entry point, custom build, module rules, lockfile, compatibility date, flags, and bindings.

For a request to build a guest and invoke it, open `wasm-build/SKILL.md` from the skill inventory before selecting or running a build script. Use the project-scoped entry when available. Follow its build and verification steps, then carry the verified binary and matching glue through the requested host call.

## Verify D1 across a fixed-binary restart

For this task, use this skill alone and follow the [local D1 guide](docs/refs/cloudflare/rust-worker-d1.md). The steps here cover the Wrangler setup and execution. Use `wasm-deploy` when the task changes the serving release and asks about retained state.

1. Identify the supplied JS entry, Wasm and runtime settings. Hash the JS and Wasm before wiring D1. Use the project's pinned Wrangler and add the binding, database name, ID and migration directory from the supplied configuration or fixture.
2. Apply migrations with `wrangler d1 migrations apply "$database" --local --config "$config" --persist-to "$state"`. Start `wrangler dev --local --config "$config" --persist-to "$state"` on loopback. Use the same config, binding and persistence directory for both processes.
3. Write a unique record through the Worker and record the status and value. Stop the first process, verify it stopped, start a second process and read the same record through the Worker. Check the returned key and value and recheck both artifact hashes.

## Choose the loader and startup sequence

For Workers, open the matching `docs/refs/` link relative to this `SKILL.md` before wiring the loader or running the first probe. This includes running a prebuilt guest directly in workerd. Apply the guide's host checks to the supplied artifacts.

- **Fixed byte-buffer ABI in a TypeScript Worker.** Read the [Workers buffer ABI guide](docs/refs/cloudflare/worker-abi.md). Follow the supplied loader and ABI for allocation ownership, view refresh after memory growth, and cleanup on success and error. Exercise the existing contract through the Worker with its supplied test inputs.
- **Rust compute library in a JS/TS Worker.** Read the [Rust library guide](docs/refs/cloudflare/rust-module-worker.md) and check the supplied wasm-bindgen loader's initialization shape. For the pinned `--target web` fixture, pass Wrangler's static `WebAssembly.Module` to `init({ module_or_path: module })`, then call the generated wrapper. For an approved package with fixed grants, also read the import checks in the [guest capabilities guide](docs/refs/cloudflare/guest-capabilities.md). Match the concrete module's import names and kinds to the approved policy, then initialize with the supplied glue and those grants.
- **TinyGo reactor in a JS/TS Worker.** Match the TinyGo release's `targets/wasm_exec.js` to the reactor. Inspect the bundled module for `_initialize`, application exports, and exact imports. In the pinned fixture, create a fresh `Go` and instance per request, instantiate Wrangler's compiled module with `go.importObject`, await `go.run(instance)`, then call the export. The shim owns `_initialize`. [TinyGo guide](docs/refs/cloudflare/tinygo-worker.md) · [Worker example](assets/examples/tinygo/worker.ts)
- **Standard Go in a JS/TS Worker.** Match the standard Go compiler's JS shim and provide application imports. Call exports while the Go runtime is active. The fixture uses a synchronous host callback during `go.run` to invoke the export before Go's `main` exits. [Go guide](docs/refs/cloudflare/go-worker.md)
- **Rust fetch handler.** Use the generated `worker-build` entry named by Wrangler. Check the custom build ran in the correct directory and the generated JavaScript and Wasm are packaged together. [Rust Worker guide](docs/refs/cloudflare/rust-worker.md)
- **Browser.** Serve core Wasm with `application/wasm` for streaming, supply imports, and call the export in the browser. Check isolation and shared memory on threaded paths.
- **Node.js.** Use file bytes or confirm the exact Node version and module mode produce the expected ESM import shape. Invoke an export after the startup required by that artifact.
- **WASI.** Match the host to the interface revision. Supply the Preview 1 imports and use command startup or reactor initialization as appropriate. For components, inspect WIT, use a component-capable host or pinned transpiled bindings, and grant the capabilities the call needs. [Host guide](docs/refs/wasm/hosts.md)

## Verify the host result

Inspect the final bundle and distinguish the compiled module, import object, initialized instance, and durable bindings. Compare the shipped Wasm and glue to the producer's digests. Resolve any failure at its earliest phase, such as bundling, instantiation, initialization, or invocation.

Choose the instance lifetime explicitly. Reuse an initialized instance only when its state and reentrancy contract support the callers. For HTTP, run the actual local server and exercise the requested route. Use a changed input to demonstrate that the output comes from the guest when the route's result could be constant. Exercise overlap or restart when the integration relies on those lifecycle properties.

Hand testing the path, exact inputs and expected status and body, initialization and state assumptions, artifact and shim hashes, and the verification command. Identify the host, runtime and tool versions, target, binary format, and compatibility settings that produced the result.
