# Reliability targets and dashboards

Link each SLI to an operation, its source signals, and a user outcome or business KPI. Explain the causal relationship and any measurement gap. For example, upload acceptance, successful index write, and search visibility measure different boundaries of time to find a newly uploaded document.

## Measure and set a target

1. Define the eligible event population, success predicate, measurement window, source, unit, and any grouping. Give the numerator and denominator for a good-event ratio, or the aggregation and population for a distribution. State how zero traffic and missing telemetry are displayed. Name the start and completion events for latency. When joining across clocks, address skew and use the same durable key for retries. Deduplicate logical work, define exclusions, and account for pending events, timeouts, and late completions. For example, a lag histogram over completed work can be paired with oldest pending age and an on-time completion ratio whose denominator includes work that missed its deadline.
2. Record the objective and its status. Translate a supplied SLA into the applicable population, window, threshold, exclusions, and reporting boundary with a source citation. Label any proposed commitment for owner review. Use production history or a representative pre-release baseline, user expectations, volume ranges, and measurement quality to support a threshold. Leave the threshold open with the baseline or owner decision required when these are missing.
3. For asynchronous completion, distinguish acceptance, publication, commit, acknowledgement, and visibility. Pick the completion event that matches the claimed outcome or name the measured boundary as a proxy and explain how to validate end-user visibility. Keep the queue's settlement signal available to explain redelivery and backlog independently of the completion SLI.

## Build the operational view

For each panel, give its purpose, source signal or query, unit, window or aggregation, dimensions, and expected reading during a known failure. Use environment and release filters where useful. Use queries executable against the supplied backend and schema when available. With a proposed schema, give the signal and query logic and mark pending integration checks.

- Put the user outcome and its eligible volume on the dashboard. Put diagnostic signals below or alongside it. Break out Healthy heartbeat freshness, Ready state with pause reason, and write attempts and errors. Show backlog age or lag beside them so the operator can distinguish a healthy but unready worker, a ready worker failing writes, and sparse or missing telemetry. Separate deployed versions for rollout comparisons.
- Verify queries against representative samples where possible. Check units, denominators, aggregation, and treatment of missing data. Explain how the panel changes when dependencies are unavailable, when the writer returns errors, and when service recovers. Link the relevant incident response and source-signal definitions.
