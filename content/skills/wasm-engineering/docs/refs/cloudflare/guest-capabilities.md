---
type: Workflow
title: Check Workers Wasm guest capabilities and artifact provenance
description: Check import policy and input bounds before guest instantiation, then verify packaged artifact digests.
tags:
- cloudflare-workers
- sandbox
- provenance
- wasm
- integrity
status: stable
x-wasm-stage: distilled
sources:
- resource: https://webassembly.github.io/spec/js-api/
  id: js
  x-wasm-source-id: src-a31e2c40cff8095c
- resource: https://webassembly.org/docs/security/
  id: sandbox
- resource: https://developers.cloudflare.com/workers/wrangler/bundling/
  id: bundle
  x-wasm-source-id: src-9c14decb7a2890e6
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T15:27:40+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
verified:
- by: process:worker-p1-security-local-workerd
  at: '2026-12-03T15:33:32+00:00'
x-wasm-id: c465ab14-f832-4652-b4db-d79f2a1da6d7
id: c465ab14-f832-4652-b4db-d79f2a1da6d7
x-wasm-word-count: 235
x-wasm-outbound-links:
- https://webassembly.github.io/spec/js-api/
- https://webassembly.org/docs/security/
- https://developers.cloudflare.com/workers/wrangler/bundling/
x-wasm-backlinks:
- source: cloudflare/index.md
  id: null
  line: 11
- source: wasm/design/host-boundaries.md
  id: e926d638-14c4-4da0-9ffe-4ccebe0a5d58
  line: 14
---

# Check Workers Wasm guest capabilities and artifact provenance

Inventory the exact compiled module before instantiation. Compare each required import's module, name, and kind with the declared policy. If you grant a callback, scope what it can do and pass only the intended object. The Wasm runtime still checks the import contract when it instantiates the approved module. [^js] [^sandbox]

The [Workers ABI example](worker-abi.md) uses an empty import allowlist. Its host checks the declared body length and counts streamed bytes while reading. Above 4,096 bytes, it rejects the request before creating the guest instance. This is an application input limit. Worker and runtime resource limits have their own enforcement boundary. See [host boundaries](../wasm/design/host-boundaries.md). [^sandbox]

Use a Wrangler dry-run bundle to record the Wasm and JavaScript actually shipped together. `tools/wasm_provenance.py record BUNDLE MANIFEST` writes SHA-256 hashes for those files and the fixture's lockfiles, toolchain selector, and Wrangler config. It records the tool versions and compatibility settings as context. Preserve the manifest as a trusted baseline. Use `verify BUNDLE MANIFEST` to check bytes against it before handing off the package. Authenticating who produced the baseline is a separate supply-chain decision. [^bundle]

Run `python3 tools/worker_p1.py security .cache/p1-receipts --install`. The probe supplies a host callback so the synthetic guest's start function can run under a matching policy. With the empty allowlist, it records the rejection and the callback stays untouched. The runner also checks oversized requests with and without a declared length and verifies that changes to each of the packaged Wasm and loader bytes are detected.

[^js]: [WebAssembly JavaScript interface](https://webassembly.github.io/spec/js-api/)
[^sandbox]: [WebAssembly security model](https://webassembly.org/docs/security/)
[^bundle]: [Wrangler bundling and dry-run output](https://developers.cloudflare.com/workers/wrangler/bundling/)
