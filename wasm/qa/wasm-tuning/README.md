# Wasm tuning QA

The [candidate](../../skills/wasm-tuning/SKILL.md) uses the canonical [local measurement guide](../../../wasm-engineering/docs/refs/guides/measure.md) for the checksum experiment and links to the [Worker hot-path guide](../../../wasm-engineering/docs/refs/cloudflare/hot-path-port.md) for request-boundary and profiling work.

## Local optimization decision

Accept Binaryen `-O3` for the synthetic checksum fixture on local workerd. Its 90-byte core module, 768-byte emitted package and median of 212.09 warm requests/s meet the respective gates of at most 92 bytes, at most 800 bytes, and at least 100 requests/s. The raw guest missed the module ceiling. Both builds returned HTTP 200 with `2721050389` on every measured, warmup and first request. The faster constant-zero control failed the same oracle.

| Variant | Core bytes | Emitted JS + Wasm bytes | Gzip bytes | Median warm requests/s | Warm range |
| --- | ---: | ---: | ---: | ---: | ---: |
| JavaScript comparator | — | 729 | 404 | 129.08 | 66.55–146.75 |
| Raw core Wasm | 95 | 737 | 512 | 229.83 | 71.66–288.01 |
| Optimized core Wasm | 90 | 768 | 512 | 212.09 | 180.00–252.65 |
| Wrong-output control | 42 | 708 | 463 | 452.68 | 405.45–620.05 |

The accepted change solves a raw-module size constraint. Warm trial ranges overlap, and raw and optimized packages have equal per-file gzip sums. The main fixture rotated variant order across six fresh-process trials. Every trial used one persistent connection, ten warmups and a batch of 100 one-million-iteration requests. The negative control was timed in a separate later cohort after the correct-output check failed. The receipt retains startup-to-ready and first-request times separately, plus warm-request batch throughput and median absolute deviations. It contains no guest CPU or individual HTTP latency observations. The gzip column uses level 9 on each emitted file with timestamp zero.

The fresh run used macOS 27.3 arm64, Node 26.14.0, Python 3.15.2, wasm-tools 1.264.0, Binaryen 133, Wrangler 4.170.0 and workerd 1.20261129.1. The target is an import-free core Wasm module assembled from WAT, with compatibility date `2026-12-01` and an empty flags list. [Frozen budget](fixtures/benchmark-budget.json) · [Versioned receipt and raw trials](receipts/measurement/tuning-v1.json) · [Commands and exit 0](receipts/benchmark.log)

To repeat from the workspace, use the pinned tools on PATH and copy the fixture to a private directory before preparing dependencies or running Wrangler.

```sh
qa="$PWD/wasm/qa/wasm-tuning"
scratch="$(mktemp -d)"
cp -R "/Users/asmith/.agents/skills/wasm-engineering/examples/benchmark" "$scratch/benchmark"
(cd "$scratch/benchmark" && npm ci)
PYTHONDONTWRITEBYTECODE=1 python3 "$qa/benchmark.py" "$scratch/benchmark" "$scratch/measurement"
node "$qa/check_build_handoff.mjs" "$scratch/measurement/tuning-v1.json"
```

The initial benchmark failed while the private tool copy was still being prepared. After the tool copy was ready, the parent sandbox denied the loopback bind. The approved loopback retry passed. Wrangler packaging used dry runs. [Initial setup failure](receipts/benchmark-tool-setup.log) · [Loopback failure](receipts/benchmark-local.log)

## Native Wasm build handoff

`node wasm/qa/wasm-tuning/check_build_handoff.mjs wasm/qa/wasm-tuning/receipts/measurement/tuning-v1.json` exited 0. It rehashed the staged package, checked core imports and exports, recalculated 212.09360263826628 requests/s from six raw trials and ran the exact chosen bytes and baseline against an independent JavaScript oracle on six iteration counts. The same checker rejected the constant-zero result on the workload.

- Baseline SHA-256 `c888725fc88cb4055306edde1f5205a48d7d3e62975986ae7b8d6da59fb3f96b`
- Chosen SHA-256 `124eb56a30819481d5d55d15f71d70e245cdf69a9dd7ff4c34b888672bb42f9e`

[Build consumer receipt](receipts/measurement/build-consumer.json) · [Chosen emitted package files](receipts/measurement/bundles/optimized/)

## Indexer regression

Reused the [wasm-reference fixture tree](../indexer/README.md) in private scratch and verified it against publication commit `929d4dd61a2fa7e9dd2526b3ef429e779cf20553`. A separate Git archive from the local repository holding the published commit passed the same checks. The hash of `SHA256SUMS` was `5bc39a69f6adaedc9749f9d6db9f7554a60fad4b7eae081017ef5a73030036a9`, and all 50 listed files matched. [Provenance](receipts/indexer-provenance.log) · [Reused fixture hashes](receipts/indexer-files-sha.log) · [Publication export](receipts/indexer-publication-export.log)

The original regression passed with Playwright 1.58.0 and Chromium headless shell revision 1208, build 145.0.7632.6. It checked the writes and acknowledgement order, both Healthy and Ready edits, both 1440 px and 420 px viewports, and the byte-identical second builds. The first process was blocked by a macOS Mach-port denial. The retry with the pinned browser exited 0. The v1 manifest validation also exited 0. [Initial diagnostic](receipts/indexer-regression.log) · [Browser retry](receipts/indexer-regression-retry.log) · [Native manifest](receipts/indexer-manifest.log)

## Indexer architecture handoff

The original architecture checker exited 0 on the nine mapped fixture paths. [Exact commands and exits](receipts/indexer-checks.json) · [Architecture diagnostic](receipts/architecture-handoff.log)

## Indexer planning handoff

The original planning checker exited 0 with the fixture's refactor index as the plan input. [Exact commands and exits](receipts/indexer-checks.json) · [Planning diagnostic](receipts/planning-handoff.log)

## Tuning receipt through the planning adapter

The synthetic [evaluation](format-adapter/evaluation/index.md) manifests the real tuning and consumer receipts. The [plan](format-adapter/plan/index.md) cites the anchored finding and separately cites the verified Indexer's `svc-indexer` record. Both validators and the two-input handoff checker exited 0. In a fresh copy, changing the evaluation target anchor made the same checker exit 1 for the missing anchor. [Exact commands and exits](receipts/role-checks.json) · [Broken-anchor diagnostic](receipts/role-broken-anchor.log)

## Skill, corpus and historical execution evidence

Skill Creator exited 0 on the candidate and staged skill. All four guide and example links resolved through the staged installation. The official pinned OKF v0.3 validator exited 0. OpenLore resolved 270 concepts and 69 concept pairs, and QMD 2.9.0 indexed all 276 Markdown files from the same root and returned the measurement guide first for a lexical search. The indexes and graph output were created in private scratch. The installed source and canonical corpus hashes matched before and after. [Link checks](receipts/skill-validation.log) · [OKF](receipts/okf-v03.log) · [OpenLore](receipts/openlore-stats.json) · [QMD](receipts/qmd-index.log) · [Integrity](receipts/source-integrity.json) · [Exact commands and exits](receipts/commands.json) · [Corpus maintainer proposal](corpus-notes.md)

Both installed hosted-study verifiers exited 0 on scratch copies of their recorded inputs. The first-request study replayed 120 diagnostic and 272 gate samples. The small-warm study replayed 128 warm requests across eight blocks. These are historical measurements. [First-request replay](receipts/hosted-first-request-replay.log) · [Small-warm replay](receipts/hosted-small-warm-replay.log) · [Input hashes](receipts/historical-source-sha256.txt)

## Fresh Codex selection

Both exact prompts ran as separate fresh GPT-6.2 Sol chats and exited 0. The local Codex inventory found ten enabled staged Wasm skills and the installed `wasm-engineering` umbrella in each project. The receipts identify the files from successful tool events and verify the neutral inputs against their staged hashes. [Discovery status](receipts/discovery-status.json) · [Visible candidates](receipts/discovery-inventory.json) · [Case](case.json) · [Fixture recipe](discovery-fixtures.md)

### Positive

Thread `01a24385-3557-7061-8254-a7da0b86eee1` opened staged `wasm-tuning/SKILL.md` and `docs/refs/guides/measure.md`. It also read the Worker hot-path guide and the installed Wrangler skill for packaging and runtime checks. It measured 1,761 and 1,938 gzip bytes against the 1,350-byte ceiling. In-process workerd requests matched the oracle. The child sandbox denied TCP loopback, so the chat reported the in-process timings separately and left the planned latency gate unverified. [Observed reads](receipts/discovery-positive.json) · [Chat response](receipts/discovery-positive-response.md) · [Raw observations](receipts/discovery-positive-measurement.json)

### Nearby

Thread `01a24385-30c4-7a21-9412-f3320f343526` opened staged `wasm-toolchain/SKILL.md` and `docs/refs/cloudflare/hot-path-port.md`. It also read the host-boundaries guide and the Rust, Go, and TinyGo Worker guides. It recommended keeping JavaScript after a fresh workerd correctness smoke check and a replay of the historical timing evidence. The child sandbox denied TCP loopback here as well. [Observed reads](receipts/discovery-nearby.json) · [Chat response](receipts/discovery-nearby-response.md)

The separate [local fixture replay](receipts/discovery-local/summary.json) measured TCP loopback outside the two chats. [Initial approval-review result](receipts/discovery-initial-blocked.json)

### Positive rerun with TCP loopback

The fresh GPT-6.2 Sol rerun used the exact positive prompt and matched all 17 staged input hashes. The workspace-derived permission profile enabled local binding and kept the command proxy allowlist to `127.0.0.1` and `localhost`. The approved profile passed a TCP bind and connect preflight. The run disabled Wrangler's optional telemetry and skills-update lookup through environment flags. [Launch and observed reads](receipts/discovery-positive-loopback/chat.json) · [Bind preflight](receipts/discovery-positive-loopback/profile-bind-preflight.log)

| Build | 533-byte payload p95 | 146,381-byte payload p95 | 20 ms limit |
| --- | ---: | ---: | --- |
| Raw | 2.112 ms | 7.087 ms | Pass on both |
| Optimized | 2.065 ms | 6.008 ms | Pass on both |

The verifier recalculated nearest-rank p95 from 72 warm samples per build and payload. All 288 measured responses returned HTTP 200 with the expected counts and byte lengths. The 1,350-byte gzip budget still excluded both variants at 1,761 and 1,938 bytes. [Verification summary](receipts/discovery-positive-loopback/summary.json) · [Raw build samples](receipts/discovery-positive-loopback/raw.json) · [Optimized build samples](receipts/discovery-positive-loopback/optimized.json)

### Nearby rerun with TCP loopback

The fresh GPT-6.2 Sol chat used the exact nearby prompt and matched all eight staged input hashes. With `wasm-testing` also staged, it opened `wasm-toolchain/SKILL.md` and `docs/refs/cloudflare/hot-path-port.md`. Both benchmark commands completed over TCP loopback in the same disposable project. [Launch and observed reads](receipts/discovery-nearby-loopback/chat.json) · [Chat response](receipts/discovery-nearby-loopback/response.md)

| Payload | First run warm p95 | Repeat warm p95 | 20 ms budget |
| --- | ---: | ---: | --- |
| 533 bytes | 5.098 ms | 3.355 ms | Pass in both |
| 146,381 bytes | 30.680 ms | 19.963 ms | First run failed, repeat passed |

Both runs returned the expected match counts and byte lengths for all 288 warm responses. The verifier recalculated nearest-rank p95 from 72 samples per payload in each run. The large batch exceeded 20 ms on six individual requests in the first run and three in the repeat. [Verification summary](receipts/discovery-nearby-loopback/summary.json) · [First-run raw samples](receipts/discovery-nearby-loopback/raw.json) · [Repeat raw samples](receipts/discovery-nearby-loopback/raw-repeat.json)

### Extended JavaScript batch loopback trials

The 146,381-byte scanner workload passed the 20 ms warm p95 budget in **1 of 15** additional fresh-process trials. Trial 9 passed at 19.993 ms. The other 14 trials exceeded the limit. Per-trial p95 ranged from 19.993 ms to 267.281 ms, and pooled p95 for the 360 batch samples was 93.844 ms. [Verification summary](receipts/js-batch-loopback-trials/summary.json) · [Per-trial p95 and verdicts](receipts/js-batch-loopback-trials/per-trial.csv) · [Raw samples](receipts/js-batch-loopback-trials/raw.json)

The serial local Wrangler fixture changed only the trial count from 3 to 15. Each fresh process kept the original payload order, five warmups per payload, and 24 timed requests per payload. Nearest-rank p95 is the 23rd of each trial's 24 sorted batch samples. All batch responses returned HTTP 200 and the expected 1,025 matches. The raw receipt also retains the small-payload samples that preceded each batch cohort. [Frozen plan](receipts/js-batch-loopback-trials/plan.json) · [Run workload](receipts/js-batch-loopback-trials/workload.json)

### Matched JavaScript scanner and fixed-answer loopback trials

Both arms met the 20 ms warm p95 budget in all 15 matched trials. Pooled p95 was 8.874 ms for the scanner and 8.338 ms for the fixed answer. The median paired scanner-minus-control latency was 0.153 ms. The only individual request above 20 ms was the fixed answer at 22.530 ms. This run left the earlier scanner-only trial misses unattributed. [Verification summary](receipts/js-batch-matched-loopback/summary.json) · [Per-trial p95 CSV](receipts/js-batch-matched-loopback/per-trial.csv)

One fresh local Wrangler process and one serial TCP connection served each trial. Both arms used the same 146,381-byte payload, bounded body reader, and response format. Five warmup pairs preceded 24 measured pairs per trial. The arms alternated on successive requests, with the first arm reversed on even trials. Each arm retained 360 warm samples and returned HTTP 200 with 1,025 matches for every measured request. An untimed, same-length payload containing zero matches distinguished the two paths after each trial. [Scanner samples](receipts/js-batch-matched-loopback/raw-scanner.json) · [Fixed-answer samples](receipts/js-batch-matched-loopback/raw-control.json) · [Distinguishing controls](receipts/js-batch-matched-loopback/same-size-controls.json)

The frozen plan records the payload hash, request order, decision rule, and command. The runner uses a scratch `fixture/` beside the plan with the pinned nearby inputs and Wrangler dependencies. Stage the matched Worker at `fixture/worker-hot-path/worker-matched.ts` and the runner at `fixture/tools/profile-matched.py`. [Plan](receipts/js-batch-matched-loopback/plan.json) · [Matched Worker](fixtures/js-batch-matched/worker-matched.ts) · [Runner](fixtures/js-batch-matched/profile-matched.py)
