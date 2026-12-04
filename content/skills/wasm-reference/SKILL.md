---
name: wasm-reference
description: Answer WebAssembly reference questions with a versioned fact or exact command and its primary source. Use for flag meanings, inspection syntax, runtime API support, WASI or WIT interfaces, Rust and Worker bindings, and tool-version lookups. Route requests to build, change, run, diagnose, or tune an artifact to the corresponding workflow.
---

# Wasm reference

Open the guide that matches the question. Use the [OKF index](docs/refs/index.md) and [glossary](docs/refs/guides/glossary.md) for navigation and terminology.

If the shared paths are unavailable in a standalone installation, open the same `docs/refs/…` or `examples/…` path under the [pinned shared corpus and examples](https://github.com/aRustyDev/agents/tree/b353646c344ac5ef7d580ec126ef18aeaf528846/content/skills/wasm-engineering).

| Lookup | Guide |
| --- | --- |
| TinyGo reactor flags and startup, standard Go targets and glue, Rust or secondary compiler options | [TinyGo Worker](docs/refs/cloudflare/tinygo-worker.md), [Go Worker](docs/refs/cloudflare/go-worker.md), [secondary toolchains](docs/refs/wasm/toolchains.md) |
| Core module inspection and validation commands | [Binary diagnosis command reference](docs/refs/guides/diagnose.md) |
| Component inspection, WIT worlds, WASI interface versions and invocation | [Component composition](docs/refs/wasm/component-compose.md), [hosts and WASI](docs/refs/wasm/hosts.md#wasi-and-components), [Wasmtime Preview 1](docs/refs/wasm/wasmtime-preview1.md) |
| Workers WebAssembly APIs, compatibility settings and bundling | [Host support](docs/refs/wasm/hosts.md), [Workers compatibility](docs/refs/cloudflare/compatibility-upgrades.md), [Wasm in a JavaScript Worker](docs/refs/cloudflare/rust-module-worker.md) |
| Rust binding targets, initializer arguments, workers-rs and worker-build versions | [Rust module bindings](docs/refs/cloudflare/rust-module-worker.md), [complete Rust Worker](docs/refs/cloudflare/rust-worker.md) |

Use the linked [TinyGo](examples/tinygo/README.md), [component](examples/secondary-hosts/README.md), and [Rust binding](examples/rust-module/README.md) fixtures for suite pins and recorded scope. For other tool versions, follow the relevant guide to the exact release, specification section, or matching binary's `--version` and subcommand `--help`. The [verification tools page](docs/refs/wasm/tools/maintenance.md) documents corpus maintenance and example runners. Follow upstream tool references for end-user flags and APIs.

Return the fact or command, the version and target it applies to, and the exact primary citation. Use the host and binary format when they affect the answer. For Workers compatibility claims, include the runtime or documented deployment scope and the relevant compatibility date and flags. Label local observations separately from upstream documentation. When the requested version is unknown or unsupported by the evidence, state that and give the closest verified version without extending its claim. Flag superseded claims only where the evidence establishes the change.

For a build or design handoff, give the OKF document UUID, root-relative Markdown path, local source ID and global source ID when present, scoped claim, and exact upstream URL or checked command. Verify these against the same record. QMD and OpenLore can locate records under the shared root. Use the Markdown routes directly if either service is unavailable. Preserve the canonical records and send proposed source or navigation changes to the corpus maintainer with supporting evidence.
