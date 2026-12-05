# 02 · Compile, link, package, and reproduce a build

Produce the exact core module, generated glue, component, or Worker package consumed by the designated host and account for build variation.

## Assessed coverage

| Host and artifact | Grade | Evidence |
| --- | --- | --- |
| Local workerd, Go/TinyGo core and TS glue | R | Four compiler/glue pairs built successfully. Each packaged Wasm digest matched compiler output under both Wrangler versions. [Compiler matrix](../../reports/worker-p0/go-upgrades.json) |
| Local workerd, Rust library plus TS and generated Rust Worker | R | The matrix checks clean-build repeatability and version-scoped Wrangler output. [Compatibility guide](../../docs/refs/cloudflare/compatibility-upgrades.md) · [Receipt](../../reports/worker-p0/worker-compat.json) |
| Bun, JS bundle plus Wasm asset | R | The emitted WebAssembly sidecar matches the source bytes. [Example](../../examples/secondary-hosts/README.md) · [Receipt](../../reports/secondary-hosts/bun.json) |
| Wasmtime native component and Node jco output | R | The runner builds WAT and WIT inputs, composes native bytes, and inspects the emitted JS and core modules. [Composition guide](../../docs/refs/wasm/component-compose.md) · [Receipt](../../reports/secondary-hosts/component-compose.json) |

## Test

Ask how to reproduce a Rust library used from TypeScript after a Wrangler upgrade. Follow the Rust module and compatibility routes. Run the [matrix](../../examples/worker-compat/README.md) in a disposable workspace. Compare raw guest binaries and normalized packaged output. Locate the separate Wasm module, matching glue, and generated entry point where applicable. For a Bun or jco case, list the exact files the new host consumes and run the secondary-host lane.

## Scoring

The installed skill scores **88/96** across 4 cases. [Case scores and evidence](../reviews/2026-12-03/mixed-rollout-rescore.md#flow-02)

Pass when the reviewer can reproduce the artifact from pinned inputs and explain each packaging step. Score byte repeatability only for the cases it checks. Explain any intentional normalization and keep it out of the raw comparison.

## Gaps and overlaps

The [clean macOS rebuild](../../reports/worker-p0/ci-build-provenance.json) verified 11 Cargo archives and the upstream wasm-bindgen release, then matched all three hashes from staging version 20. Independent CI reproduction and full secondary compiler coverage remain open. Flow [06](06-test-and-upgrade.md) owns version-change behavioral verdicts, and Flow [09](09-boundary-and-provenance.md) owns packaged identity and trust.
