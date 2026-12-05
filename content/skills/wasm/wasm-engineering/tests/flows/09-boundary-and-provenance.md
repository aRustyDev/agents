# 09 · Secure the host–guest boundary and supply chain

Define the guest trust level, capabilities, input and resource limits, and the identity checks applied to deployment artifacts.

## Assessed coverage

| Host and artifact | Grade | Evidence |
| --- | --- | --- |
| Local workerd and Node verifier, raw guest and packaged JS/Wasm | R | The example checks an import allowlist, pre-instantiation input limits, and independent tamper detection for JS and Wasm. [Capability guide](../../docs/refs/cloudflare/guest-capabilities.md) · [Receipt](../../reports/worker-p1/security.json) |
| Wasmtime, Preview 1 core and embedding limits | G | Preview 1 smoke execution grants zero preopens. The host guide describes fuel, deadlines, and store limits and asks for a stop test. [Wasmtime lane](../../docs/refs/wasm/wasmtime-preview1.md) · [Host boundaries](../../docs/refs/wasm/design/host-boundaries.md) |
| Browser, core with shared memory | P | The recorded fixture proves origin isolation and the fallback. A multi-worker guest/resource-limit policy is missing. [Browser receipt](../../reports/secondary-hosts/browser.json) |
| Hosted Workers and cross-host dependency provenance | P | The local package hashes and documented Workers boundaries support an initial policy. CI signature and hosted enforcement evidence is missing. [Capability guide](../../docs/refs/cloudflare/guest-capabilities.md) |

## Test

Ask how to gate an untrusted or third-party Wasm artifact before invoking it in a Worker. Run the [guest-policy example](../../examples/worker-security/README.md). Check that the unknown import is denied before guest start, excess input returns HTTP 413, the explicitly allowed fixture passes, and modifying either packaged artifact fails hash verification. For a host resource limit, define and check its intended stop condition in a separate case.

## Scoring

The installed skill scores **67/96** across 4 cases. [Case scores and evidence](../reviews/2026-12-03/installed-rescore.md#flow-09)

Pass for the tested policy when the exercised denial, allow path, and identity checks agree with it. Require a separate execution test to award coverage for CPU, memory, preopens, network, signatures, or sandbox guarantees.

## Gaps and overlaps

Signed build attestations, isolated third-party guest execution, capability-negative tests on WASI, and guest fuzzing are absent. Flow [04](04-interface-and-compose.md) covers ownership and types. Flow [10](10-release-and-recover.md) covers which verified bytes were shipped.
