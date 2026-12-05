# Small warm latency on the private staging Worker

Across eight blocks in IAD and EWR, scanner client p95 was 99.4 ms and no-op p95 was 81.5 ms against a 200 ms budget. The scanner exceeded 200 ms on 1 of 64 requests and the no-op on 0 of 64. On the one slow scanner request, the binding round trip alone took 202.7 ms.

## Client, proxy and Worker time

One Python client sent 533 bytes through the local Node proxy and the same private Workers service binding. Two immutable versions contained the same JS byte digest. Each block sent one first POST and three warmups, followed by eight adjacent scanner/no-op pairs. The first arm was balanced by block and version. All 160 scheduled requests returned the expected four matches and joined to a proxy observation and a version-specific successful Worker trace. A separate body with the same length returned zero scanner matches and four no-op matches on each version. [Frozen protocol](../../../../assets/examples/worker-hot-path/hosted/small-warm-protocol.json) · [Per-request receipt](hosted-small-warm.json)

| Scope | Scanner p50 / p95, ms | No-op p50 / p95, ms |
| --- | ---: | ---: |
| Client through oracle | 36.19 / 99.36 | 35.91 / 81.47 |
| Node callback through body buffered | 34.74 / 97.86 | 33.73 / 79.07 |
| Node request preparation | 0.14 / 0.28 | 0.14 / 0.55 |
| Binding dispatch through body buffered | 34.53 / 97.73 | 33.60 / 78.93 |
| Binding dispatch to headers | 30.98 / 62.91 | 31.97 / 67.61 |
| Headers through body buffered | 2.17 / 23.65 | 1.94 / 21.16 |
| Worker wall | 0.00 / 1.00 | 0.00 / 1.00 |
| Worker CPU | 0.00 / 1.00 | 0.00 / 0.00 |

Proxy durations use Node’s monotonic clock. Within one request, preparation plus upstream round trip equals proxy total, and wait for headers plus drain equals the upstream round trip. Percentiles are calculated separately for each interval. The client includes the Unix socket round trip, response decoding and oracle check. Worker wall and CPU are independently reported in whole milliseconds. A reading of zero is below the reported resolution. The binding wait includes runtime and transport work on the path to and from the Worker.

## Warm blocks and uncertainty

| Block | Scanner p95 ms | No-op p95 ms | Over 200 ms, scan / no-op | Paired median Δ ms |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 211.0 | 67.1 | 1 / 0 | +21.9 |
| 2 | 122.5 | 88.6 | 0 / 0 | +0.7 |
| 3 | 99.4 | 113.8 | 0 / 0 | -4.5 |
| 4 | 74.2 | 81.5 | 0 / 0 | -7.3 |
| 5 | 55.1 | 119.2 | 0 / 0 | -9.6 |
| 6 | 45.9 | 38.2 | 0 / 0 | -2.0 |
| 7 | 37.2 | 34.7 | 0 / 0 | +0.9 |
| 8 | 36.5 | 40.8 | 0 / 0 | -2.2 |

The median of the eight block-level median paired scanner-minus-no-op differences was -2.1 ms (conservative 95% interval -9.6 to +21.9 ms). Each arm contributed eight requests per block, so the block p95 is the block maximum. Descriptive Wilson 95% intervals for the individual miss rate were 0.3%–8.3% for the scanner and 0.0%–5.7% for the no-op. Isolate and location reuse limit independence.

The warm-phase rows included 0 scanner and 0 no-op requests with scan ordinal one. The eight scheduled first requests had client p95 165.5 ms. The 24 warmups had client p95 62.4 ms. Both cohorts are recorded separately.

## Individual warm exceedances

| Block / arm / trial | Colo / ordinal | Client ms | Proxy prepare / headers / drain ms | Proxy total ms | Worker wall / CPU ms |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 / scan / round-1-js-warm-small-10012 | IAD / 13 | 211.02 | 0.17 / 48.36 / 154.39 | 202.92 | 0 / 0 |

The slowest warm request was round-1-js-warm-small-10012. Its wait for headers was 48.36 ms and its body drain took 154.39 ms. As a descriptive comparison after the run, the other seven scan requests in that block had medians of 40.69 and 4.60 ms respectively. These spans include the binding runtime and response handling. The proxy cannot distinguish delays within the remote transport.

## Historical scope and recovery

The previous four-language gate run recorded 421.5 and 408.7 ms client elapsed for two of 32 small warm JS requests, both in its first CDG block. Their Worker CPU was 0 ms and wall time was 1 and 0 ms respectively. The two earlier CDG misses have no proxy spans. The current receipt can localize only its own requests. The four-language decision still comes from that earlier cohort, where no port met both CPU savings gates. [Historical study and gates](first-request-study.md)

The local preflight used Node 26.14.0, Wrangler 4.170.0 and workerd 1.20261129.1. Delay controls exercised the actual forwarding callback against local workerd. On hosted Cloudflare Workers, both version readbacks matched the tested JS bytes at compatibility date 2026-12-01 with no flags. The hosted engine revision was unreported. After the final block, deployment readback showed the original version at 100% and release A served the original D1 value. [Runbook and replay command](../../../../assets/examples/worker-hot-path/README.md) · [Receipt and restoration](hosted-small-warm.json)
