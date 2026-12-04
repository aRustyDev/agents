# Workload design

Write the comparison question and the decision it informs. Choose a baseline with matching conditions and change only the intended variable where feasible. For profiling, use a representative workload and record tool settings, sampling interval, and overhead. For a benchmark, delimit the operation and timing window, and record warmup and per-repetition results.

| Profile | Question |
| --- | --- |
| Steady load | Can the system sustain the expected traffic mix and concurrency within its targets? |
| Soak | Does latency, backlog, memory, or another resource drift over sustained operation? |
| Spike | How does the system absorb an abrupt surge and how long does it take to recover? |
| Stress | Where does saturation begin, how does the system degrade, and can it recover? |
| Scaling | How do throughput, tail latency, utilization, or cost change across given capacities or replica counts? |

Record code and configuration revisions, hardware or service sizing, dependency configuration, data volume and distribution, protocol and request mix, generator location, seed, warmup, measured duration, rate or concurrency, repetition count, and reset/cooldown. Distinguish offered work from completed throughput. Note which cache or state conditions each repetition starts with.

Pick workload-specific metrics such as per-operation tail latency, errors and timeouts, throughput, saturation, queue lag, and recovery time. Record units, collection method, acceptance thresholds, and stop conditions when available. Compare runs under equivalent conditions and explain mismatches, noise, or limited sample sizes. When a threshold is open, report measured results and keep the acceptance gate open. Include raw or summarized evidence that can reproduce the comparison.
