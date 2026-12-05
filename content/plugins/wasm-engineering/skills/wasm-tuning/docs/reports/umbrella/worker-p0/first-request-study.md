# First-request latency on the dedicated staging Worker

No port qualified. Large warm p95 CPU was 1 ms for JS, 4 ms for Rust, 8 ms for Go and 4 ms for TinyGo. JS missed the 200 ms small warm latency limit at 408.7 ms p95. All 20 scanner first requests and all 20 no-op first requests finished within 500 ms. The median paired scanner-minus-no-op latency was +1.7 ms (95% interval -1.6 to +5.1 ms).

## Matched first requests

Each adjacent pair contains one first scanner POST and one first no-op POST after separate activations of byte-identical twins. Both used the same private service binding, body, bounded read, trial logging and response fields. Each timed body contained 146,381 bytes and returned 1,025 matches. Both twins returned zero scanner matches and 1,025 no-op matches for an untimed, same-length body without matching rows. [Frozen design](../../../../assets/examples/worker-hot-path/hosted/first-request-protocol.json) · [Raw requests and trace matches](hosted-first-request.json)

| Arm | Phase | Requests | Client p50 / p95 ms | Worker CPU p50 / p95 ms | Worker wall p50 / p95 ms | Over 500 ms | 95% interval for first miss rate | Scan ordinal 1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| scan | first | 20 | 111.2 / 116.4 | 1 / 4 | 2 / 6 | 0 | 0.0–16.1% | 2 |
| skip | first | 20 | 109.3 / 117.9 | 1 / 1 | 2 / 3 | 0 | 0.0–16.1% | 2 |
| scan | warm | 40 | 108.8 / 115.7 | 1 / 2 | 2 / 4 | 0 | — | 0 |
| skip | warm | 40 | 110.8 / 126.3 | 0 / 1 | 2 / 3 | 0 | — | 0 |

Both arms reported CDG in every pair. There were zero discordant misses. The exact two-sided discordance p-value was 1. The per-arm intervals are descriptive Wilson intervals. Repeated isolates and locations limit independence.

Neither matched arm reproduced the historical miss. The 20 observations per arm give a descriptive 95% upper bound of 16.1% on the exceedance rate. Both original misses were in ARN and all matched pairs were in CDG. The original two outliers remain unattributed. In the earlier run, the 516.1 ms and 666.1 ms JS requests used 4 ms and 1 ms of request CPU in ARN. Their scan ordinals were 1 and 24. End-to-end client time includes the local proxy, private transport and response handling. The Worker trace has its own timing scope. [Earlier samples](hosted-hot-path.json)

The slowest first scanner request measured 302.6 ms client, 4 ms CPU, 6 ms Worker wall, ordinal 1 at CDG. The slowest no-op measured 118.1 ms client, 0 ms CPU, 2 ms Worker wall, ordinal 7 at CDG. Both timings include a complete client round trip.

## Four-language port decision

Sixteen activations of the original four immutable versions produced 272 output-checked, CPU-matched first and warm requests. Every Wasm request built a guest and copied its input. The original limits require first p95 ≤500 ms, small and large warm p95 latency ≤200 and ≤350 ms, and warm CPU p95 ≤10 ms. A port also needs a large CPU saving of ≥1 ms and ≥20%, a large latency saving of ≥10% and small latency ≤110% of JS. Each first p95 is the maximum of four observations. [Original decision rule](../../../../assets/examples/worker-hot-path/hosted/protocol.json)

| Implementation | First p95 ms | Small warm p95 CPU / latency ms | Large warm p95 CPU / latency ms | Failed gates |
| --- | ---: | ---: | ---: | --- |
| js | 117.3 | 0 / 408.7 | 1 / 176.4 | small warm latency |
| rust | 170.0 | 0 / 125.4 | 4 / 136.9 | ≥1 ms CPU saving, ≥20% CPU saving |
| go | 131.1 | 3 / 112.5 | 8 / 123.3 | ≥1 ms CPU saving, ≥20% CPU saving |
| tinygo | 112.9 | 0 / 109.6 | 4 / 118.2 | ≥1 ms CPU saving, ≥20% CPU saving |

All four first requests on the original JS version passed. Two of the 32 small warm JS requests exceeded 200 ms, both in the first block. They took 421.5 and 408.7 ms at the client, with 0 ms reported Worker CPU and 1 and 0 ms reported Worker wall time. The provider measures CPU in whole milliseconds. These two requests warrant examining the private request path. The 120 matched diagnostics and the earlier benchmark were excluded from these gates. [Reproduction and recovery](../../../../assets/examples/worker-hot-path/README.md)

| Original JS activation | Colo | Scan ordinal | Client ms | Worker CPU ms | Worker wall ms |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | CDG | 1 | 117.3 | 4 | 7 |
| 2 | CDG | 24 | 107.3 | 0 | 2 |
| 3 | CDG | 1 | 116.0 | 4 | 6 |
| 4 | CDG | 24 | 107.5 | 0 | 2 |

The separate 10-second hosted CPU profile recorded 50 ms of samples during a load window with 989 validated requests. The scanner frame `countMatchingLines` accounted for 2 ms flat (4%). The bounded body reader accounted for 10 ms flat and 17 ms cumulative. Attribution to either historical first request remains unresolved. [CPU profile](hosted-first-request.pprof.gz)

## Scope and recovery

Cloudflare Workers, compatibility date 2026-12-01, no compatibility flags. The local preflight used Node 26.14.0, Wrangler 4.170.0 and workerd 1.20261129.1. The original guest packages were built with Rust 1.100.1 targeting wasm32-unknown-unknown, Go 1.27.4 targeting js/wasm and TinyGo 0.45.0 targeting wasm with matching glue. The hosted engine revision is unreported. [Package and compiler inventory](hosted-hot-path.json)

An initial attempt stopped after a credential expired. A second stopped on one missing tail event. Each restored release A at 100% and read back the existing D1 value. The completed study started afresh, subscribed to two tails and required fresh version-scoped readiness after every activation. Its recovery also returned the original release and D1 value. [Credential interruption](first-request-auth-attempt.json) · [Incomplete tail](first-request-tail-attempt.json) · [Completed journal](hosted-first-request.json)
