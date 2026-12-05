---
type: Workflow
title: Check Workers Wasm guest capabilities and artifact provenance
description: Check import policy and input bounds before guest instantiation, then verify producer identity, final
  module digests and staged version content.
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
- resource: https://docs.openssl.org/3.5/man1/openssl-cms/
  id: cms
- resource: https://developers.cloudflare.com/api/resources/workers/subresources/beta/subresources/workers/subresources/versions/methods/create/
  id: create
- resource: https://developers.cloudflare.com/api/resources/workers/subresources/beta/subresources/workers/subresources/versions/methods/get/
  id: readback
- resource: https://cli.github.com/manual/gh_attestation_verify
  id: builder
- resource: https://cli.github.com/manual/gh_release_verify-asset
  id: upstream
generated:
  by: codex/wasm-engineering
  at: '2026-12-04T04:07:39+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
verified:
- by: process:worker-p1-security-local-workerd
  at: '2026-12-03T15:33:32+00:00'
- by: codex/signed-staging-package-verification
  at: '2026-12-03T21:39:39+00:00'
- by: codex/local-ci-provenance-controls-and-rebuild
  at: '2026-12-04T04:09:08+00:00'
x-wasm-id: c465ab14-f832-4652-b4db-d79f2a1da6d7
id: c465ab14-f832-4652-b4db-d79f2a1da6d7
x-wasm-word-count: 475
x-wasm-outbound-links:
- https://webassembly.github.io/spec/js-api/
- https://webassembly.org/docs/security/
- https://developers.cloudflare.com/workers/wrangler/bundling/
- https://docs.openssl.org/3.5/man1/openssl-cms/
- https://developers.cloudflare.com/api/resources/workers/subresources/beta/subresources/workers/subresources/versions/methods/create/
- https://developers.cloudflare.com/api/resources/workers/subresources/beta/subresources/workers/subresources/versions/methods/get/
- https://cli.github.com/manual/gh_attestation_verify
- https://cli.github.com/manual/gh_release_verify-asset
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

## Require a signed package before staging upload

Use the signed-package procedure in `examples/worker-security/README.md` when the release requires a trusted producer. Verify the detached CMS signature over the manifest with the release operator’s pinned issuer and producer certificates. The manifest fixes the destination, runtime settings, entry point and complete inventory. Check the JS entry, generated glue and core Wasm separately. Upload the same verified bytes from memory. [^cms] [^create]

On dedicated Workers staging, record the full manifest SHA-256 as the version tag. Retrieve that version by UUID with its modules, then compare the returned names, media types, sizes and digests against the manifest. Record the traffic assignment before and after the upload. [^readback]

The Rust arithmetic fixture returned `42` on local workerd. Five controls stopped before upload, including a valid signature from a second producer under the same fixture issuer. The staging version returned all three signed modules. See `reports/worker-p0/signed-staging-version.json` for the observed version and hashes. This fixture establishes package identity under a locally enrolled issuer. For new uploads, run the `verify-ci` preflight in `examples/worker-security/README.md`. Enroll the reviewed repository, full ref and commit independently. Require the hosted workflow certificate to identify that workflow and revision. Verify its signed build record against the Rust source, Cargo lock and crate hashes, and the JS entry. Authenticate the wasm-bindgen archive against the upstream release and tagged revision. Compare the three final digests with the exact upload snapshot. A missing build record, wrong workflow or substituted dependency stops the upload before Cloudflare authentication. [^builder] [^upstream]

[^js]: [WebAssembly JavaScript interface](https://webassembly.github.io/spec/js-api/)
[^sandbox]: [WebAssembly security model](https://webassembly.org/docs/security/)
[^bundle]: [Wrangler bundling and dry-run output](https://developers.cloudflare.com/workers/wrangler/bundling/)

[^cms]: [OpenSSL CMS verification](https://docs.openssl.org/3.5/man1/openssl-cms/)
[^create]: [Cloudflare Create Worker Version](https://developers.cloudflare.com/api/resources/workers/subresources/beta/subresources/workers/subresources/versions/methods/create/)
[^readback]: [Cloudflare Get Worker Version](https://developers.cloudflare.com/api/resources/workers/subresources/beta/subresources/workers/subresources/versions/methods/get/)

[^builder]: [Verify GitHub Actions identity and artifact attestations](https://cli.github.com/manual/gh_attestation_verify)
[^upstream]: [Verify an immutable release asset](https://cli.github.com/manual/gh_release_verify-asset)
