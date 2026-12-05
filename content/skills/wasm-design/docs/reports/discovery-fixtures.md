# Prepare the two discovery probes

Use Codex CLI 0.173.0 with the normal model and user skills. The observed model was GPT-6.2 Sol. The prompts in [case.json](case.json) are the complete user messages. Store the observed route and assertions outside both projects. Use separate private directories and keep the installed umbrella available.

## Raw inputs

- The positive project receives only [requirements.md](fixtures/design-input.md) and its discoverable skills. It describes the operation, byte count and encoding, Rust allocator ownership constraint, overlap and growth conditions, and local settings. It leaves the interface open.
- The nearby project receives [boundary v1](fixtures/boundary-v1.md), [vectors](fixtures/vectors-v1.json), [loader](fixtures/loader.ts), the [starter handler](fixtures/worker.ts), [Wrangler config](fixtures/wrangler.jsonc), [package](fixtures/package.json), and [dependency lock](fixtures/package-lock.json). It also receives the freshly built import-free core binary as `guest.wasm`. The binary's SHA-256 was `5901c7347e2c222ef2a322655437f40fd82b0821191a02b659e88f0a4776b1d4`. [Raw input checksums](receipts/discovery-inputs.sha256)

In the read-only extraction source at `/Users/asmith/.agents/skills/wasm-engineering`, verify the [input checksums](receipts/source-inputs.sha256) and copy `examples/worker-abi` to scratch. Build from that copy with upstream Rust 1.100.1 and its matching `wasm32-unknown-unknown` standard library. Cargo 1.100.1 compiled the pinned dependency-free crate with the following command. The artifact digest is the observed build identity. Compiler or platform changes can change the bytes.

```sh
cargo build --locked --offline --release --target wasm32-unknown-unknown
wasm-tools validate target/wasm32-unknown-unknown/release/worker_abi.wasm
shasum -a 256 target/wasm32-unknown-unknown/release/worker_abi.wasm
```

Install the lockfile with npm 11.21.3 and Node 26.14.0 in the scratch fixture, or seed `node_modules` with the same lockfile's local install. Wrangler 4.170.0 resolves workerd 1.20261129.1. The fixture uses compatibility date `2026-12-01` and an empty flag list. The nearby project receives the resolved dependencies so it can run locally with its supplied guest.

```sh
qa='/Users/asmith/Documents/ChatGPT/Skills/wasm/qa/wasm-design'
positive="$(mktemp -d)/project"
nearby="$(mktemp -d)/project"

python3 "$qa/prepare_discovery.py" positive "$positive"
python3 "$qa/prepare_discovery.py" nearby "$nearby" \
  --guest "$worker_fixture/target/wasm32-unknown-unknown/release/worker_abi.wasm" \
  --node-modules "$worker_fixture/node_modules"

prompt() { python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$qa/case.json" "$1"; }
codex exec --ephemeral --json --skip-git-repo-check --sandbox workspace-write \
  -C "$positive" "$(prompt positive)" </dev/null
codex exec --ephemeral --json --skip-git-repo-check --sandbox workspace-write \
  -C "$nearby" "$(prompt nearby)" </dev/null
```

## Evaluator observations

- Positive. Require a successful file-read event for the staged `wasm-design/SKILL.md` and the ABI guide. Look for a contract with explicit byte lengths and UTF-8 policy, guest allocation and caller release, a refreshed view after growth, per-request state, and cleanup after failure. A returned design can choose separate input and output allocations or an in-place transform if the lifetime and errors remain explicit.
- Nearby. Require a successful file-read event for the staged `wasm-integration/SKILL.md` and record the supporting guide actually opened. Check the guest is retained, the loader is used, and a Worker request passes through the fixed ABI. Use the success and invalid-input vectors to distinguish real guest calls and confirm single-owner cleanup. An in-process workerd test may exercise the fetch path when the child sandbox blocks a listener.

Record thread ID, model, exit, visible candidates, exact prompt, actual reads and runtime outcome. A claim of skill use requires a file-read event.
