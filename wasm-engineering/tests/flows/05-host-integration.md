# 05 · Integrate with a host and manage execution

Load the right artifact, supply the intended imports and capabilities, and prove startup, invocation, and any relevant state lifetime.

## Assessed coverage

| Host and artifact | Grade | Evidence |
| --- | --- | --- |
| Local workerd, core plus JS/TS and generated Rust Worker | R | The Rust fixtures returned the expected result. The Go and TinyGo fixtures served 24 correct responses and two wrong-family controls failed at instantiation. [Compiler matrix](../../reports/worker-p0/go-upgrades.json) |
| Local workerd, Rust Worker and D1 binding | R | A migration, rejected write, and restart exercise host persistence. [D1 guide](../../docs/refs/cloudflare/rust-worker-d1.md) · [Receipt](../../reports/worker-p0/rust-worker-d1.json) |
| Browser and Bun, core with a JS import | R | Chromium streams both isolation paths and Bun runs source and the bundled sidecar. [Browser/Bun guide](../../docs/refs/wasm/browser-bun.md) · [Browser](../../reports/secondary-hosts/browser.json) · [Bun](../../reports/secondary-hosts/bun.json) |
| Node.js and Deno, import-free core | R | The core probes record direct imports and export calls. [Recorded probes](../../docs/refs/wasm/refined/js-host-probes.md) |
| Node.js and Wasmtime, Preview 1 core | R | Both hosts run the command. [Node](../../examples/diagnose/receipt.json) · [Wasmtime](../../reports/secondary-hosts/wasmtime-preview1.json) |
| Wasmtime component and Node jco ESM/core | R | The composed export returns the same result in a native component host and generated Node JS. [Receipt](../../reports/secondary-hosts/component-compose.json) |
| Hosted Workers, regular Wasm bundle | R | Both deployed Rust builds used the verified D1 binding and compatibility settings. Restored A read B’s row. [Hosted receipt](../../reports/worker-p0/hosted-staging-rollback.json) The deployed Rust versions used the same DB binding under a 50/50 rollout. Both wrote and read the expanded schema. [Mixed rollout receipt](../../reports/worker-p0/hosted-mixed-rollout.json) |

## Test

Ask the reviewer to identify the target and invocation sequence from a project's artifact. Run the matching [primary or secondary example](../../README.md#use). Check repeated invocation, heap or binding persistence when relevant, and that the host provides the actual imports. In the D1 case, reopen the database after restart and query a previously accepted record. In Chromium, distinguish isolation and shared memory from actual thread scheduling.

## Scoring

The installed skill scores **175/192** across 8 cases. [Case scores and evidence](../reviews/2026-12-03/mixed-rollout-rescore.md#flow-05)

Pass only for the tested combination when actual loading, startup, import satisfaction, and contract result agree with the guide. If persistence is required, require observable state across the lifecycle boundary in the prompt.

## Gaps and overlaps

Workers shared-memory threading, hosted WASI adapters, KV/R2/Durable Objects, browser worker threading, and additional browser engines lack executable coverage here. Flow [04](04-interface-and-compose.md) owns the interface contract, and Flow [10](10-release-and-recover.md) owns state across releases.
