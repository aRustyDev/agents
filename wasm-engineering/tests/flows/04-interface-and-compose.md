# 04 · Design interfaces and compose modules or components

Specify a typed or byte-level contract, assign ownership of guest resources, and check that the provider and consumer interoperate.

## Assessed coverage

| Host and artifact | Grade | Evidence |
| --- | --- | --- |
| Local workerd, Rust core with TypeScript ABI | R | UTF-8, view invalidation after growth, request overlap, and zero live allocations were checked. [ABI guide](../../docs/refs/cloudflare/worker-abi.md) · [Receipt](../../reports/worker-p0/worker-abi.json) |
| Wasmtime native component and Node jco ESM/core | R | An `s32` provider composes and both hosts return `42`; a same-name `s64` provider is rejected. [Composition guide](../../docs/refs/wasm/component-compose.md) · [Receipt](../../reports/secondary-hosts/component-compose.json) |
| Browser and JS hosts, core boundary | G | The ABI guide covers representations, ownership, and memory-view lifetime. The browser/Bun fixture exercises a simple function import. [ABI concepts](../../docs/refs/wasm/design/abi-memory.md) |

## Test

Ask for a JS/Rust integration that exchanges UTF-8 and grows memory. Run the [Workers ABI fixture](../../examples/worker-abi/README.md) and check view refresh, per-request results, and zero allocations on success and failure. For a plugin-style request, run the [component lane](../../examples/secondary-hosts/README.md) and inspect the WIT before invoking the composed result in both hosts.

## Scoring

The installed skill scores **63/72** across 3 cases. [Case scores and evidence](../reviews/2026-12-03/mixed-rollout-rescore.md#flow-04)

Pass when the design names parameter layout and ownership, including cleanup or rejected inputs, or proves the WIT provider resolves the expected interface with a type-mismatch control. A scalar component receipt covers its typed adapter only.

## Gaps and overlaps

Component resources, lists and strings, borrowed handles, and multi-package interface evolution lack executable coverage. Flow [05](05-host-integration.md) owns provider capability wiring and execution. Flow [06](06-test-and-upgrade.md) owns upgrade verdicts.
