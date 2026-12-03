# WASM Engineering

A standalone Agent Skill for compiling, integrating, and verifying WebAssembly for Cloudflare Workers. Start with [SKILL.md](SKILL.md) or browse the [OKF reference corpus](docs/refs/index.md).

## Use

Make this skill folder available to your agent's skill loader. It needs no OpenLore or QMD installation for ordinary reference reads. The examples list their own pinned dependencies.

- [Standard Go in a TypeScript Worker](examples/go/README.md)
- [TinyGo in a TypeScript Worker](examples/tinygo/README.md)
- [Rust module in a TypeScript Worker](examples/rust-module/README.md)
- [Complete Rust Worker](examples/rust-worker/README.md)
- [Binary diagnostics](examples/diagnose/README.md) and [local measurements](examples/benchmark/README.md)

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

Set `LORE_OKF_ROOT` to a `lore_okf` checkout matching [the recorded source and lockfile fingerprints](maintainers/lore-okf-lock.json). Set `LORE_OKF_PYTHON` to use a separately synchronized environment there. The recorded graph used Python 3.14.7. [Maintainer setup and recipes](maintainers/README.md)
