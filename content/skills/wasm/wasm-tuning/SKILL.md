---
name: wasm-tuning
description: Benchmark and optimize an existing WebAssembly module or Worker. Compare build variants against compressed size, startup, CPU, warm latency, or throughput budgets, verify equivalent outputs, and choose the artifact to keep or ship. Use for post-link optimization and measured hot-path tuning after a Wasm implementation exists.
---

# Wasm tuning

Read the [measurement workflow](docs/refs/guides/measure.md) for size, startup, and warm measurements. Use the [benchmark fixture](assets/examples/benchmark/README.md) for a local correctness-checked comparison. For an existing Worker hot path, use the profiling and request-boundary methods in the [hot-path workflow](docs/refs/cloudflare/hot-path-port.md) and its [local scanner fixture](assets/examples/worker-hot-path/README.md).

1. Record the baseline, the workload and its oracle, and the budget with units and a decision rule before changing flags or code. Pin the input distribution, concurrency, warmup, runtime, and package contents. For Workers, record the compatibility date and flags.
2. Validate each build and compare the behavior at the normal entry point, including edge cases that would distinguish a shortcut from a correct implementation. Check the host-facing ABI when transforming bytes. Reject any output mismatch before ranking variants.
3. Measure the bytes that the budget actually covers. Report raw module bytes, emitted package bytes, and compressed bytes separately, with the compression method and settings. Separate process readiness, first request, warm end-to-end performance, and guest CPU. Include glue, copies, and initialization when they run on the measured path. Retain individual samples, report the statistic and spread, and explain uncertainty near a budget boundary.
4. Give build or deploy the baseline and chosen artifact digests, input identity, environment, raw samples, correctness evidence, and the decision against each gate. Recompute a reported metric from the samples and rerun an equivalence check on the exact chosen bytes. Scope local and historical measurements to their original environments.
