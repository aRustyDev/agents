# Profile a reported symptom

Use a profile when a specific resource or wait hypothesis could explain the first evidenced departure. State the suspected mechanism, expected signature, and evidence that would weaken it before choosing a tool. Locate the service, revision, instance or worker, path, time window, and relevant traffic or event cohort from the incident trace.

| Hypothesis | Measurement and comparison |
| --- | --- |
| CPU saturation or expensive execution | Compare CPU samples and time per request or delivery under comparable throughput. Check runnable time, limits or throttling, and whether the suspected stacks account for the measured cost. |
| Allocation pressure or retained memory | Compare allocations per unit of work and GC time for churn. Compare retained heap after comparable work and collection points for growth. Correlate pressure or pauses with the affected window. |
| Latency from queues, blocking, or dependencies | Use trace timing and queue age to locate the critical path. Measure queue wait and service time, including relevant pool, lock, I/O, and downstream waits. Use a wall-time, blocking, or dependency-specific capture where the trace leaves the cause open. |

Prefer an existing relevant capture or a bounded test on representative traffic. Record the capture tool and command or query, interval, version, sample scope, workload, and overhead that could change the result. Compare with a healthy window or controlled run with comparable load, inputs, and configuration. If reproduction uses synthetic traffic, give its setup and the material differences from the incident. Capture live profiles within authorized access and operational limits.

Attach or cite the result at the finding. Tie significant stacks, allocations, or waits to the affected boundary and compare the effect with the reported degradation. Give the metric, units, and expected direction or threshold for a rerun and include affected outcomes such as success rate or backlog age when they matter. If the profile lacks the required coverage or comparison, explain what it leaves unresolved and specify the next capture.
