# wasm-toolchain verification

The [candidate skill](../../../content/skills/wasm-toolchain/SKILL.md) selects a host-compatible toolchain only after a measurable port decision. Its primary route opens [the Workers hot-path guide](../../../content/skills/wasm-engineering/docs/refs/cloudflare/hot-path-port.md), OKF record `c5413e9a-b9f1-4102-8079-f282e008ad25`. The [command ledger](receipts/commands.json) records exact invocations and exits. The [source integrity receipt](receipts/source-integrity.json) covers the installed umbrella, workspace entry, canonical corpus, and Indexer snapshot.

## Matched comparison and decision

Both payloads count LF-delimited UTF-8 records beginning with the five bytes `WARN `. The 533-byte and 146,381-byte inputs returned exactly 4 and 1,025 matches. The final record has no trailing newline. The unchanged hosted verifiers replayed 272 original gate samples, then 272 matched-study gate samples and 120 separate diagnostic requests. Only the matched-study gate cohort drives the following table. [Raw source hashes, metrics, gates, and decision](format-adapter/evaluation/decision.json)

| Historical hosted route | First p95 ms | Small warm p95 latency ms | Large warm p95 latency ms | Large warm p95 CPU ms |
| --- | ---: | ---: | ---: | ---: |
| JavaScript | 117.3 | 408.7 | 176.4 | 1 |
| Rust | 170.0 | 125.4 | 136.9 | 4 |
| Go | 131.1 | 112.5 | 123.3 | 8 |
| TinyGo | 112.9 | 109.6 | 118.2 | 4 |

**Reject the port under the original policy.** Each Wasm route needed to save at least 1 ms and 20% of large warm p95 CPU. All three used more CPU than the JS baseline. JS missed its 200 ms small-warm client budget. Keep the baseline deployed and take the specified paired scanner/no-op measurement through the same private binding.

**Accept TinyGo under the synthetic CPU rule.** Replace the minimum CPU savings requirement with an allowance of 3 ms above baseline and keep the other gates. TinyGo and Rust each use 4 ms, and TinyGo wins on 118.2 ms versus 136.9 ms large warm p95. The decision consumer recomputed both outcomes from the hashed raw inputs and reproduced the tuning and build handoffs. The original and alternative policies are for the recorded workload only. No hosted traffic was generated in this session.

## Local Wasm execution

Fresh loopback workerd measurements ran the JS baseline and both core Rust variants. Every timed request and the edge controls passed the original oracle. The raw binary matched the existing Rust 1.100.1 artifact. Binaryen 133 regenerated the optimized binary byte for byte. Node 26.14.0, Wrangler 4.170.0, and workerd 1.20261129.1 ran on macOS 27.3 arm64 at compatibility date `2026-12-01` with an empty flag list. The raw and optimized variants cleared this run's size and latency gates. This loopback run measured end-to-end timings without provider request CPU. A fresh Rust compilation attempt stopped because the offline sysroot rebuild lacked the `wasip1` package. [Local raw measurements](receipts/local-comparison.json)

| Fresh local route | Small warm p95 ms | Large warm p95 ms | Shipped bytes |
| --- | ---: | ---: | ---: |
| JavaScript | 1.785 | 8.973 | 2,260 |
| Raw Rust | 1.852 | 5.329 | 3,930 |
| Binaryen-optimized Rust | 1.779 | 5.215 | 4,234 |

The build consumer also checked the recorded TinyGo 0.45.0 core reactor and release-matched shim in Node. The module validated and a fresh initialized instance for each input returned 4, 1,025, 0, and 3 on the two measured payloads, the empty input, and the prefix control. The accepted handoff records the target `wasm`, `-buildmode=c-shared`, Go 1.27.4 and LLVM 22.1.4, Binaryen 133, shim provenance, explicit initialization, and Workers compatibility settings. [TinyGo executable receipt](receipts/tinygo-consumer.json)

## Indexer regression

Reused the [published wasm-reference snapshot](../indexer/README.md). All 50 hashes matched before testing a complete relocated copy. The native v1 manifest validated. The pinned Playwright 1.58.0 Chromium headless shell ran the unchanged checker and verified both Healthy and Ready edits, both 1440 px and 420 px viewports, and the original write and acknowledgement assertions. The first Chromium launch hit the parent sandbox's Mach-port restriction. The local browser retry exited 0. [Regression output](receipts/indexer-regression-retry.log)

## Architecture handoff

The original checker exited 0 against the native v1, authentic legacy, evaluation, refactor, current-state, greenfield, raw requirements, sparse evaluation, and plan fixtures from the copied snapshot. [Architecture output](receipts/architecture-handoff.log)

## Planning handoff

The original checker exited 0 against the published plan and refactor index. It verified source citations for 29 tasks, direct requirement or decision citations for 12 gates, and 81 local links. [Planning output](receipts/planning-handoff.log)

## Candidate output handoff

The [evaluation](format-adapter/evaluation/index.md) contains the actual versioned replay receipt. The [consumer plan](format-adapter/plan/index.md) links a task to that finding and a separate task to the native Indexer `svc-indexer` record. Both manifests and the two-input handoff exited 0 in private scratch. A fresh copy with only the finding target changed to `#finding-missing` failed with the expected exit 1. The published adapter passed again against the verified native Indexer. [Handoff checks](receipts/role-checks.json)

## OKF navigation and retrieval

Skill Creator validated the candidate and the staged package. All eight direct guide and example links resolved. The pinned OKF v0.3 validator found zero errors and warnings. The graph resolved the canonical root as `/docs/refs` with 270 concepts and 69 explicit pairs. The graph loader rejected traversal through a symlink, so it ran directly on the canonical source root with all reports in scratch. QMD 2.9.0 indexed that same corpus in a scratch database and retrieved the hot-path guide ranked first for an exact lexical query. [Staged links](receipts/navigation.json) · [Graph statistics](receipts/graph-stats.json) · [QMD search](receipts/qmd-search.json) · [Corpus notes](corpus-notes.md)

## Fresh Codex selection

The [case manifest](case.json) and [fixture recipe](discovery-fixtures.md) define the exact prompts, neutral raw inputs, tool versions and expected observable behavior. The [selection receipt](receipts/discovery.json) includes the file-open events, thread IDs, model, visible candidates and observed answers.

The full-family rerun staged all 11 available Wasm candidates, including `wasm-testing`, with the installed `wasm-engineering` umbrella enabled. [Visible candidates](receipts/discovery-full-family-inventory.json)

- **Positive passed.** The fresh chat opened `wasm-toolchain/SKILL.md` and the canonical Workers hot-path guide. It recommended keeping JavaScript and identified the missing local request CPU measurement.
- **Nearby passed.** The fresh chat opened `wasm-tuning/SKILL.md` and the canonical measurement guide. It verified both Rust variants and found that variant B met the 7.00 ms budget at 6.769 ms p95. Variant A measured 7.337 ms.

The earlier receipt retains the interim run that used the installed umbrella for the nearby case while `wasm-tuning` was still unavailable.

## Reproduce the Wasm evidence

From the Skills workspace, prepare an isolated copy of the original runner, pinned local fixtures, and recorded hosted evidence.

```sh
workspace='/Users/asmith/Documents/ChatGPT/Skills'
installed='/Users/asmith/.agents/skills/wasm-engineering'
source="$workspace/wasm-engineering"
qa="$workspace/wasm/qa/wasm-toolchain"
scratch="$(mktemp -d)"
bench="$scratch/bench"
mkdir -p "$bench/examples" "$bench/reports/worker-p0" "$scratch/cache"
cp -R "$installed/tools" "$bench"
for example in worker-hot-path worker-abi benchmark; do
  cp -R "$source/examples/$example" "$bench/examples/$example"
done
cp "$source/reports/worker-p1/hot-path.json" "$bench/recorded-local.json"
for name in hosted-hot-path hosted-first-request; do
  cp "$installed/reports/worker-p0/$name.json" "$installed/reports/worker-p0/$name.pprof.gz" "$bench/reports/worker-p0/"
done

guide="$source/docs/refs/cloudflare/hot-path-port.md"
python3 "$qa/replay_decision.py" produce "$bench" "$guide" "$scratch/decision.json"
python3 "$qa/replay_decision.py" consume "$bench" "$guide" "$scratch/decision.json"
```

For a fresh local run, use Node 26.14.0, wasm-tools 1.264.0, Binaryen 133, and the scratch copy of the benchmark's locked Wrangler/workerd installation. If `node_modules` is absent, run `npm ci --prefix "$bench/examples/benchmark"` with its cache in scratch. The replay uses the original prebuilt Rust module from the copied workload. Loopback listeners must be available.

```sh
XDG_CACHE_HOME="$scratch/cache" python3 "$qa/replay_local.py" "$bench" "$scratch/local"
```

To reproduce the Indexer regression and both original handoffs, use the commands in the [snapshot README](../indexer/README.md). The [adapter generator](make_adapter.py) takes the replayed decision, verified v1 `index.md`, and a new output directory. The [command ledger](receipts/commands.json) shows the validator and two-input handoff commands.
