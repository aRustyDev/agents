---
name: wasm-security
description: Decide whether to trust a WebAssembly producer or approve a new or changed security boundary. Use only when the requested outcome is an acceptance decision, a security policy, or evidence that tampering, a prohibited capability, or a resource overrun is rejected. Running under an existing approval with fixed grants belongs solely to wasm-integration.
---

# Verify a Wasm trust boundary

For a local call with an approved package and established grants, follow the integration workflow.

For a packaged Worker, open the [Workers guest capability and provenance workflow](docs/refs/cloudflare/guest-capabilities.md) by resolving its path relative to this `SKILL.md` before opening examples or running a verifier. For another embedding, start with the [host boundaries guide](docs/refs/wasm/design/host-boundaries.md). Identify the host, compiler and target, binary format, and runtime settings. For Workers, include Wrangler and workerd versions, compatibility date, flags, and bindings.

## Verify the package and producer

- Establish the expected producer, trust root, destination, and manifest or attestation policy from an independently trusted source. A SHA-256 digest compared with a trusted baseline identifies bytes. A digest supplied with the package cannot authenticate the producer. Use a verified signature or attestation when approval depends on producer identity. Pin the builder, revision, and reviewed inputs when the policy requires build provenance. Keep a reproducible input record when independent rebuilds are required.
- Verify the manifest signature and signer, then compare the complete shipped inventory with the manifest, including the entry JavaScript, generated glue, and Wasm. Check the entry point, runtime settings, and destination against the receiving policy. Instantiate or hand off the same verified bytes. Repeat the check at the consumer boundary. The [signed arithmetic fixture and controls](assets/examples/worker-security/README.md) and its package verifier (`tools/shared/signed_worker.py` in the packaged skill or `packages/tools/wasm/signed_worker.py` in an agents checkout) show this gate and a changed-glue check.

## Verify the host's grants

- Compare the actual compiled module's import module, name, and kind with the policy before instantiation or start. Confirm the import signatures and scope of the objects actually supplied by the host. Review what JavaScript glue and host callbacks can reach, including bindings, secrets, filesystem, and network.
- Enforce request size and shape before guest execution, including bytes read from a stream when length is absent. Record which limits the application enforces. For CPU, memory, or time guarantees, test the stop condition on the selected runtime with its configured controls.
- Exercise a denied import or input and observe the rejection before guest start. Exercise an allowed request afterward and record the result. Include a changed module or unexpected signer and confirm it fails the package gate before use.

## Hand off the decision

Give integration or deployment a versioned receipt with the approval decision, trusted identity and verification method, manifest digest and module inventory, host grants and limits, and a repeatable verification command. Include the negative control and the allowed result.
