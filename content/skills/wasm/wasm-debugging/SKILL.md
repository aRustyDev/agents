---
name: wasm-debugging
description: Diagnose an observed WebAssembly failure in a Worker, loader, or local runtime. Use this skill alone to localize and repair a failing request after an upgrade. Diagnose compile and link errors, startup failures, and guest traps, then verify the smallest repair against the original request and a working control.
---

# Debug a Wasm failure

Start with the failing command or request and its raw error. Use the [binary and import diagnosis guide](docs/refs/guides/diagnose.md) to inspect the bytes the host actually loads. Record the artifact path and SHA-256, binary format, target, compiler, loader, and runtime versions. Check the same artifact in a working control. Keep other inputs fixed when testing a suspected mismatch.

| First failed boundary | Discriminating check |
| --- | --- |
| Decoding | Inspect the format header, section bounds, and first unreadable byte offset. A truncated section never reaches linking. |
| Validation | After decoding, check types and instruction constraints with the intended host's features. A host `CompileError` alone does not distinguish this from decoding. |
| Linking | Compare actual imports with the supplied namespace, field, kind, and type. Read signatures from the artifact or matching interface. Check loader and guest build identity before changing glue. |
| Instantiation | Once imports match, isolate instance construction. Check segment bounds, imported resources, and a core start-function trap, which can surface before an instance is returned. |
| Guest initialization | After instantiation, isolate the loader's startup call and prerequisites such as WASI command startup, reactor initialization, or runtime readiness. |
| Export invocation | Once initialized, run one known input. Capture the trap or incorrect result and inspect the signature, value bounds, and memory or ABI assumptions. |
| Host binding or state | Record the actual binding operation and outcome. Compare a known-good binding or state with the same guest and request. Check persisted state independently when it can outlive the Worker version. |

For an existing post-upgrade failure, use this workflow and its linked guides for the complete diagnosis and repair. For a local Worker, start the lockfile's Wrangler with `wrangler dev --local --config "$config"`, check a working route, and reproduce the failing request. Use [compatibility comparisons](docs/refs/cloudflare/compatibility-upgrades.md) to compare the packaged payloads and vary one implicated setting. Record Wrangler and workerd versions, compatibility date and flags, and loader and Wasm digests. Use [release and observability](docs/refs/cloudflare/release-and-observe.md) to correlate a request ID with its execution stage, serving version, and deployed artifact digest. Label the evidence with the actual environment and how it was obtained.

Change the smallest input implicated by the evidence, then rerun the original entry point and retain a working control. If you cannot verify recovery, name the next check and the result that would disprove the diagnosis. Hand off the environment, bytes or digest and how to obtain them, exact failing command, raw exception, phase, repair or next check, and control. The [local diagnostic example](assets/examples/diagnose/README.md) demonstrates the decode-versus-link distinction.
