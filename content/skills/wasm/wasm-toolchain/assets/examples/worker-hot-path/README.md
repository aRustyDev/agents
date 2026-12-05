# Profile and port a Workers log scan

Use Rust 1.100.1 with `wasm32-unknown-unknown`, Node.js, npm, `wasm-tools` 1.264.0, and Binaryen 133. This example reuses the [existing benchmark's Wrangler and workerd pins](../benchmark/README.md) and the [ABI example's boundary helpers](../worker-abi/README.md).

From the agents checkout, run:

```sh
python3 packages/tools/wasm/worker_p1.py hot-path .cache/p1-receipts --install
```

Set `WASM_TOOLS` or `WASM_OPT` to an executable path when needed. The runner captures `hot-path-baseline.cpuprofile` from the loopback Worker inspector and requires a sample in `countMatchingLines`. Open the capture in DevTools to inspect the baseline.

The workload counts lines with the exact byte prefix `WARN `. Both payload sizes contain multibyte UTF-8 and omit the final newline. The runner also checks empty input, near-miss prefixes, and an unterminated matching line. It compares the TypeScript implementation, raw Rust Wasm, and the same binary processed with Binaryen.

Timing starts at the loopback client and includes body processing, the Wasm instance and copy where used, and response parsing. Each variant and batch size gets three fresh-process trials, five warmups, and 24 warm samples per trial. The receipt includes first-request median, warm p50 and p95, throughput, packaged JavaScript and Wasm bytes, and the import, export, and custom-section inventory. The sample budget allows 8 KiB of extra bundle bytes, requires a 10% reduction in large-batch warm p95, and allows 20% small-batch p95 overhead. Missing that budget is a valid benchmark outcome.

## Compare four implementations on private staging

The [hosted protocol](hosted/protocol.json) fixes the body generator, traffic order, sample counts, absolute budgets and port decision before a run. Use the JS baseline, the Rust core module with a TypeScript handler, the Go command with its matching JS glue, and the TinyGo reactor with its matching glue. Each request reads the same bounded body. Every Wasm request constructs a guest instance and copies its input once. The fixture measures a request-local guest lifecycle.

Install the pinned Wrangler with `npm ci --prefix examples/rust-worker-d1`. Put Go 1.27.4, TinyGo 0.45.0 with matching Go and Binaryen, and Rust 1.100.1 with the `wasm32-unknown-unknown` target on the build path. From the agents checkout, prepare an unused directory and run the local oracle first.

```sh
python3 packages/tools/wasm/hosted_hot_path.py prepare .cache/scan-packages
```

The staging command expects the existing private D1 rehearsal service, its target file, and its **currently active** single version at 100% in `EXPECTED_VERSION`. It checks the original release and reference record before uploading. With authorization for that Worker, supply a new receipt path.

```sh
python3 packages/tools/wasm/hosted_hot_path.py hosted .cache/scan-packages \
  --target "$STAGING_TARGET" --approve-worker "$STAGING_WORKER" \
  --expected-version "$EXPECTED_VERSION" --receipt .cache/scan-receipt.json
```

The runner activates all four uploads in each of four counterbalanced blocks. It checks version, byte count, and prefix count on each timed response and joins each request to the deployed version's Cloudflare CPU trace using a human-readable trial label emitted by the common handler. First-request latency is the first scan after routing readiness. Consult the returned isolate ID and invocation ordinal when investigating reuse. Small and large warm samples alternate over one private service binding. Client latency includes that transport, the response parse, and the oracle check. The separate JS profiling window exercises the same large body under concurrent load.

The receipt includes the immutable bundle hashes, upload sizes, first and warm latencies, request CPU, sequential throughput, every decision gate, and the original release and D1 readback. If a run is interrupted, inspect the journal and live deployment before changing traffic. Restore the recorded previous version only if a benchmark version still serves the Worker. Read `/version` and the recorded rehearsal row after recovery. Each retry uses a fresh receipt path.

Replay the decision and check the stored evidence offline with `python3 packages/tools/wasm/hosted_hot_path.py verify reports/worker-p0/hosted-hot-path.json`.

The default run waits 1.15 seconds outside each trial before sending the next body. This kept the live tail from sampling away CPU events during the recorded run. Throughput divides completions by the sum of measured request durations. Use the receipt's location counts, four first observations per implementation, and whole-millisecond CPU values when interpreting small differences. A missing CPU event leaves the decision incomplete. The journal records restoration even when measurement fails.

If the profile API cannot locate a loaded isolate, repeat the separate capture with sustained traffic on the recorded JS version. The command checks the previously restored version, collects a new profile, rolls traffic back, and reads the D1 row again.

```sh
python3 packages/tools/wasm/hosted_hot_path.py retry-profile .cache/scan-receipt.json \
  --target "$STAGING_TARGET" --approve-worker "$STAGING_WORKER"
```

## Investigate a first-request latency miss

Use the [matched-pair protocol](hosted/first-request-protocol.json) when a baseline misses its first-request budget and the deployed CPU evidence leaves the cause uncertain. This fixture is scoped to the four immutable versions and original D1 staging deployment in the [four-language receipt](https://github.com/aRustyDev/agents/blob/96b9de3204d0a3f2724ea0995a79b25b2bd436b4/wasm-engineering/reports/worker-p0/hosted-hot-path.json). It verifies the pinned JS bytes against the provider before uploading two byte-identical diagnostic versions. The [pinned scanner](hosted/pinned-scanner.js) is the original JS upload. To repeat the matched local preflight, use Python 3.11 or later with the skill dependencies and the pinned Wrangler installation. The original four-language package directory is also accepted in place of that file.

```sh
python3 packages/tools/wasm/first_request.py prepare assets/examples/worker-hot-path/hosted/pinned-scanner.js .cache/matched-first
python3 packages/tools/wasm/first_request.py hosted .cache/matched-first .cache/first-study.json \
  --target "$STAGING_TARGET" --approve-worker "$STAGING_WORKER" \
  --expected-version "$EXPECTED_VERSION"
python3 packages/tools/wasm/first_request.py verify .cache/first-study.json
```

Both arms send the same 146,381 bytes through the same private service binding, bounded body reader and POST handler. An equal-length header selects either the original scanner or a fixed answer for the fixture length. The response echoes the selected arm. Before timing locally and during untimed staging controls, a different body of the same length yields zero scanner matches and 1,025 no-op matches. This catches accidentally measuring the scanner twice.

For each of 20 adjacent pairs, activate both twins. Use the fixed order with ten scanner-first and ten no-op-first pairs. After each activation, verify the version through the service binding and wait for two fresh health events on each of two live tail subscriptions. A missing trial can be recovered from the other subscription using its exact version and trial label. The first measured POST can reach a previously used isolate. Separate first and warm POSTs and compare their end-to-end latency with the trial's Worker CPU, available wall time, colo and scan ordinal. Read the per-arm exceedance interval and paired difference together. A no-op miss establishes that the shared path can cross the budget. Locating a particular slow hop requires additional instrumentation. If neither arm misses, the sample bounds the observed rate on that path.

A separate cohort reruns the original four-language decision on the original versions. It uses the same bodies, guest lifecycle, block order, warmups and gates. Keep matched trials and profiling traffic outside that decision. On completion, verify the original deployment at 100% and read its existing D1 value. Use an unused receipt path for each attempt. The verifier also works offline against the [recorded staging study](https://github.com/aRustyDev/agents/blob/96b9de3204d0a3f2724ea0995a79b25b2bd436b4/wasm-engineering/reports/worker-p0/hosted-first-request.json).

After an interrupted study, use the journal to recover on the explicitly approved staging Worker. The command checks the recorded deployment identity before restoring traffic and verifying the D1 row. Preserve the interrupted receipt separately from the completed cohort.

```sh
python3 packages/tools/wasm/first_request.py recover .cache/interrupted-study.json \
  --target "$STAGING_TARGET" --approve-worker "$STAGING_WORKER"
```

## Locate a small warm latency miss

Use the [small warm protocol](hosted/small-warm-protocol.json) for the 533-byte fixture on the private staging binding. It compares the existing scanner and fixed-answer no-op on the same Worker handler. An untimed all-nonmatching body of the same length must produce zero for the scanner and four for the no-op. Predeclare the 200 ms client p95 budget before running. The load includes eight activation blocks of eight warm pairs each, with counterbalanced order. Each block also records its first request and three warmups separately.

From the agents checkout, use the project Python environment (3.11 or later) and the pinned Wrangler installation described above. The local preflight exercises the matched module and the real forwarding callback against workerd. It injects delays before upstream headers and during body drain and checks that the proxy assigns each delay to the corresponding interval. With authorization for the dedicated staging Worker, supply its target, expected baseline version and an unused receipt path.

```sh
python3 packages/tools/wasm/small_warm.py preflight .cache/small-warm-preflight.json
python3 packages/tools/wasm/small_warm.py hosted .cache/small-warm-preflight.json .cache/small-warm.json \
  --target "$STAGING_TARGET" --approve-worker "$STAGING_WORKER" --expected-version "$EXPECTED_VERSION"
python3 packages/tools/wasm/small_warm.py verify .cache/small-warm.json
```

The Python timer encloses the Unix socket call, response parse and oracle. Node records monotonic durations from callback entry through request preparation, binding fetch to response headers, and buffering the response body. The upstream round trip includes the last two spans. The receipt joins this proxy observation and the provider’s whole-millisecond Worker CPU and wall time by the trial and verified Worker version. All arms retain the same request and response shape. Use per-trial durations and the per-block distributions to locate a budget crossing. A slow fetch-to-headers span can include the local binding runtime, private transport, routing and Worker execution. Separate clocks cannot locate a single network hop.

The run reads back both immutable modules before changing traffic and restores the original release at 100% with its D1 reference row. A missing join stops the run. Inspect its journal and live deployment before using the interrupted-study recovery command above against that journal. Use a fresh receipt for a retry. Replay the [completed receipt](https://github.com/aRustyDev/agents/blob/96b9de3204d0a3f2724ea0995a79b25b2bd436b4/wasm-engineering/reports/worker-p0/hosted-small-warm.json) offline with the same verify command. This cohort measures JS and the no-op. The four-language port decision comes from its own gate cohort.
