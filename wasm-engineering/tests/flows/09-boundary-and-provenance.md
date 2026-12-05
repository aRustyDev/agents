# 09 · Secure the host–guest boundary and supply chain

Define the guest trust level, capabilities, input and resource limits, and the identity checks applied to deployment artifacts.

## Assessed coverage

| Host and artifact | Grade | Evidence |
| --- | --- | --- |
| Local workerd and Node verifier, raw guest and packaged JS/Wasm | R | The example checks an import allowlist, pre-instantiation input limits, and independent tamper detection for JS and Wasm. [Capability guide](../../docs/refs/cloudflare/guest-capabilities.md) · [Receipt](../../reports/worker-p1/security.json) |
| Wasmtime, Preview 1 core and embedding limits | G | Preview 1 smoke execution grants zero preopens. The host guide describes fuel, deadlines, and store limits and asks for a stop test. [Wasmtime lane](../../docs/refs/wasm/wasmtime-preview1.md) · [Host boundaries](../../docs/refs/wasm/design/host-boundaries.md) |
| Browser, core with shared memory | P | The recorded fixture proves origin isolation and the fallback. A multi-worker guest/resource-limit policy is missing. [Browser receipt](../../reports/secondary-hosts/browser.json) |
| Hosted Workers, signed JS entry, wasm-bindgen glue and core Wasm | R | The upload gate rejected three byte changes, a changed manifest and an unexpected certified producer. Cloudflare returned the same three module digests and manifest tag for the new version. [Pre-upload controls](../../reports/worker-p0/signed-package-controls.json) · [Hosted readback](../../reports/worker-p0/signed-staging-version.json) |
| Cross-host dependency provenance | P | The fixture binds the final package to a locally enrolled signer. Independent CI identity and signed evidence of upstream dependency builds remain open. [Trust scope and reproduction](../../examples/worker-security/README.md) |

## Test

Ask how to gate an untrusted or third-party Wasm artifact before invoking it in a Worker. Run the [guest-policy example](../../examples/worker-security/README.md). Check that the unknown import is denied before guest start, excess input returns HTTP 413, the explicitly allowed fixture passes, and modifying either packaged artifact fails hash verification. For a host resource limit, define and check its intended stop condition in a separate case.

For staging provenance, replay the signed manifest and pre-upload controls in the [signed-package procedure](../../examples/worker-security/README.md). Require rejection before upload for each mutated module and the alternate certified signer. On authorized staging, require a version UUID, its manifest tag and matching hashes computed from all three remotely retrieved modules.

## Scoring

The installed skill scores **82/120** across 5 cases. [Case scores and evidence](../reviews/2026-12-03/mixed-rollout-rescore.md#flow-09)

Pass for the tested policy when the exercised denial, allow path, and identity checks agree with it. Require a separate execution test to award coverage for CPU, memory, preopens, network, signatures, or sandbox guarantees.

## Gaps and overlaps

The [CI gate receipt](../../reports/worker-p0/ci-build-provenance.json) records upstream release verification and pre-upload rejection of a genuine signature from the wrong workflow. Acceptance of a Worker record from the enrolled organizational workflow remains open. Isolated third-party guest execution, WASI capability denials and guest fuzzing also remain open. Flow [04](04-interface-and-compose.md) covers ownership and types. Flow [10](10-release-and-recover.md) covers which verified bytes were shipped.
