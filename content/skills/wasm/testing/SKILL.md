---
name: wasm-testing
description: Use for a requested Wasm correctness matrix or compatibility verdict across named configurations. Compare baseline and proposed Wrangler/workerd, compiler and glue, or compatibility settings with live probes, a negative control, and a restored positive. Diagnosing and repairing an existing post-upgrade failure belongs solely to wasm-debugging.
---

# Wasm testing

Start with [Workers compatibility and upgrades](docs/refs/cloudflare/compatibility-upgrades.md) and the [pinned local fixture](assets/examples/worker-compat/README.md) for Wrangler, workerd, glue, and module registry changes. Use the [host guide](docs/refs/wasm/hosts.md) to choose host-specific probes for browser, Node.js, Bun, WASI, or components. For same-release D1 persistence, follow the [D1 restart workflow](docs/refs/cloudflare/rust-worker-d1.md).

1. Read the build receipt and verify artifact and loader digests, core or component format, and the expected typed imports and exports before invoking the guest. Compare bundled Wasm against the input digest. Use a private copy for mutations, generated files, and runtime state.
2. Name the baseline and proposed rows and write the expected observation for each before running them. Record host and version, compiler and target, matching glue, and for Workers the resolved Wrangler and workerd versions, compatibility date, flags, and module rules. Change one setting per comparison where possible. Name coupled changes, such as a Wrangler upgrade that also changes workerd or a compiler paired with its release glue.
3. Probe the same request or workload for each matched pair. Demonstrate a relevant negative control and restore the matched configuration. Require its positive behavior again. For D1, verify a write, stop and restart the same release with the identical persistence directory, and read the retained record. Exercise the assertion itself with an intentionally wrong expectation.
4. Report expected and actual results, exits and diagnostics, artifact hashes, and replay commands per row. Distinguish baseline and candidate passes, expected failures, unexpected failures, skips, and unavailable hosts. Scope the verdict to the configurations that ran. Send any unexpected failed row and its closest passing control to `wasm-debugging`, preserving both replay commands and the first differing observation.
