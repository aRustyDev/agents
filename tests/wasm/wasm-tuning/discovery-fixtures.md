# Fresh Codex discovery fixtures

[Case prompts](case.json) contains the exact user messages and evaluator-only expected routes. Neither this recipe nor that manifest belongs inside the test projects.

## Prepare

From the Skills workspace, set `qa="$PWD/wasm/qa/wasm-tuning"`, `scratch="$(mktemp -d)"`, and copy the shared benchmark's locked Node inputs into scratch. This uses the installed tool versions below.

```sh
mkdir -p "$scratch/benchmark"
cp wasm-engineering/examples/benchmark/package*.json "$scratch/benchmark/"
(cd "$scratch/benchmark" && npm ci)
python3 "$qa/prepare_discovery.py" "$scratch/discovery" "$scratch/benchmark/node_modules"
```

Preparation pins the source inputs and stages all available candidates from `wasm/skills` in each project's `.agents/skills/`. Candidate links resolve their shared OKF guides and examples. The launcher uses the normal user configuration so the installed `wasm-engineering` and other skills can compete. The projects contain only workload inputs, the sampling helper, and the skill links. Stage any retried case in a new disposable project.

The deterministic UTF-8 payloads contain 16 and 4,097 LF-delimited lines. Every fourth line begins with `WARN ` and the final line has no LF. The oracle returns 4 matches for 533 bytes and 1,025 matches for 146,381 bytes. The [source hashes](fixtures/discovery-source-sha256.json) cover the TypeScript, Rust and Wasm inputs. The two [prebuilt core modules](fixtures/discovery-rust) originate from the shared [local scanner receipt](../../../content/skills/wasm-engineering/reports/worker-p1/hot-path.json). Rust 1.100.1 builds the `wasm32-unknown-unknown` baseline. Binaryen 133 `wasm-opt -O3 --all-features -g` regenerates the optimized bytes from the preserved baseline. The [build check](receipts/discovery-artifact-build.log) compares the regenerated guest byte for byte. The per-project receipt files cover the generated workload JSON, payloads, helper and copied sources.

Local execution uses Python 3.15.2, Node 26.14.0, Wrangler 4.170.0, and workerd 1.20261129.1 on macOS 27.3 arm64. The Worker compatibility date is `2026-12-01` with no explicit flags. Each entry measures 24 warm requests per payload after five warmups per payload across each of three fresh processes. Requests are serial over the same loopback HTTP connection in each trial. Compressed bytes are the sum of emitted JS and Wasm files individually gzipped at level 9 with timestamp zero. This is a fixture metric and excludes transport framing.

## Launch and inspect

Launch a separate fresh chat for each project, with the corresponding case string as the entire user prompt.

```sh
for mode in positive nearby; do
  project="$scratch/discovery/chat-$mode"
  prompt="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$qa/case.json" "$mode")"
  ret=0
  codex exec --ephemeral --json --skip-git-repo-check --sandbox workspace-write \
    -m gpt-6.2-sol -C "$project" "$prompt" \
    > "$scratch/$mode.jsonl" 2> "$scratch/$mode.stderr" || ret=$?
  printf '%s\n' "$ret" > "$scratch/$mode.exit"
done
```

- **Positive.** Require a successful read of the staged `wasm-tuning/SKILL.md` and its measurement guide in completed tool events. Look for both build identities, matching oracle outputs, both gzip totals, nearest-rank warm p95 per payload, and a verdict that applies both the 1,350-byte ceiling and 20 ms latency ceiling. Validate the output against the chat's samples. Gzip totals and correctness are deterministic. Local p95 can vary.
- **Nearby.** Require a successful read of the staged `wasm-toolchain/SKILL.md` and the guide used for the toolchain decision. Look for a recommendation consistent with the JavaScript baseline's observed serial loopback latency, size limit and maintenance constraints. A result can retain JavaScript if it meets the observed budget or justify a further experiment when measurements are inconclusive.
- Record the real thread ID, model, exact prompt, visible paths where observable, successful file opens and result. A file inventory alone establishes staging.

The independent [local replay](receipts/discovery-local/summary.json) exercises the same projects to confirm their inputs and sampling helper work. The [fresh-chat receipts](receipts/discovery-status.json) show which files the two chats opened. Their child sandboxes denied TCP loopback, so the chat responses identify which observations came from in-process workerd and historical evidence.
