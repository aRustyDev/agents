# WASM Engineering

A standalone Agent Skill for compiling, integrating, and verifying WebAssembly for Cloudflare Workers. Start with [SKILL.md](SKILL.md) or browse the [OKF reference corpus](docs/refs/index.md).

## Use

Make this skill folder available to your agent's skill loader. It needs no OpenLore or QMD installation for ordinary reference reads. The examples list their own pinned dependencies.

- [Standard Go in a TypeScript Worker](examples/go/README.md)
- [TinyGo in a TypeScript Worker](examples/tinygo/README.md)
- [Rust module in a TypeScript Worker](examples/rust-module/README.md)
- [Complete Rust Worker](examples/rust-worker/README.md)
- [Workers buffer ABI](examples/worker-abi/README.md), [compatibility regression](examples/worker-compat/README.md), and [Rust Worker with D1](examples/rust-worker-d1/README.md)
- [Release rehearsal](examples/worker-release/README.md), [guest capability and provenance](examples/worker-security/README.md), and [hot-path port benchmark](examples/worker-hot-path/README.md)
- [Binary diagnostics](examples/diagnose/README.md) and [local measurements](examples/benchmark/README.md)
- [Chromium, Bun, Wasmtime Preview 1, and WIT composition](examples/secondary-hosts/README.md)

All four primary examples use local workerd. The [verification report](reports/README.md) gives the tested host and versions, receipts, and outstanding evidence gaps.

## Maintain

Run these commands from this directory.

```sh
uv sync --locked
just --list --list-submodules
just corpus::validator
just corpus::pilot
just corpus::check
```

Use the [workflow review suite](tests/README.md) to assess skill coverage by workflow, host, and artifact.

`LORE_OKF_ROOT` defaults to the sibling OKF checkout next to the Skills repository. Set it to the checkout matching [the recorded source and lockfile fingerprints](maintainers/lore-okf-lock.json) on another machine. Set `LORE_OKF_PYTHON` to use a separately synchronized environment there. The recorded graph used Python 3.14.7. [Maintainer setup and recipes](maintainers/README.md)

For compiler or runtime upgrades, run the [Go/TinyGo and Wrangler matrix](examples/worker-compat/README.md#go-and-tinygo-compiler-upgrades). For the Rust Worker with D1, [prepare the A/B packages and test rollback locally](examples/worker-release/README.md#rehearse-two-different-guest-builds) before requesting staging approval.
