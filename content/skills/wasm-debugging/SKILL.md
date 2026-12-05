---
name: wasm-debugging
description: Diagnose an observed WebAssembly failure in a Worker, loader, or local runtime. Use for CompileError, LinkError, startup failures, guest traps, or Wasm release errors. Locate the first failing phase, then verify a focused fix against the same binary and a working control.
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

For a failed Worker after a tool or configuration change, use [compatibility comparisons](docs/refs/cloudflare/compatibility-upgrades.md) to compare packaged payloads and vary one setting. Record the Wrangler and workerd versions, compatibility date and flags, and loader and Wasm digests. For a request-level signal, use [release and observability](docs/refs/cloudflare/release-and-observe.md) to correlate request ID, execution stage, actual serving Worker version, and deployed artifact digest. Identify whether the evidence is a local run, a replay, or a new observation in the named environment.

Change the smallest input implicated by the evidence, then rerun the original entry point and retain a working control. If you cannot verify recovery, name the next check and the result that would disprove the diagnosis. Hand off the environment, bytes or digest and how to obtain them, exact failing command, raw exception, phase, repair or next check, and control. The [local diagnostic example](examples/diagnose/README.md) demonstrates the decode-versus-link distinction.
