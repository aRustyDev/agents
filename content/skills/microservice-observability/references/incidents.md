# Alerting and incident workflows

Page for a sustained impact or a condition requiring urgent operator action. Route early warnings and persistent instrumentation gaps to the appropriate owner. Link the affected user outcome, diagnostic signals, dashboard, and runbook from each alert. Specify the trigger or query, threshold status, evaluation window and pending duration, scope, impact, owner and destination, response, and clearing condition. Explain what happens with low volume and missing data. If SLO burn rate is used, tie the windows and thresholds to the objective and its error budget. Use deduplication and suppression rules that preserve visibility of separate failure modes.

## Run the response

For each important alert or canary failure, write the first evidence to inspect, which observations distinguish the likely causes, the operator's next action, the escalation owner or role, and the recovery checks. Give the time window or query filters and use a request, event, trace, or release ID for drill-down. A worker's fresh heartbeat with Ready false and a reason points to admission prerequisites. Ready true with attempted-write errors points to the write path. Confirm both against evidence and investigate missing telemetry separately. Use scoped, authorized mitigations and verify that work resumes, user outcomes recover, and alerts clear. Preserve relevant incident and audit evidence under its retention and access rules.

For any automation, state the trigger, preconditions, authorized action and actor, bounds or stop condition, verification and failure escalation. Treat new automation as proposed pending authorization. Describe how the action is recorded and how an operator can stop or reverse it where applicable.

## Verify changes and learn from incidents

- Capture a pre-release baseline for representative traffic and failure paths. Gate a canary using the user outcome and diagnostic evidence for the suspected failure modes. Define the comparison window or sample size, the pass condition, and what stops or reverses the rollout. In a queue-backed flow, where applicable, verify fail → retry → successful commit → acknowledge, and readiness pause → dependency recovery → resumed work. Anchor the gate with `gate-` and link to the signal definitions and response so downstream tests can refer to the exact evidence.
- After an incident, map detection and diagnosis gaps to specific signals, queries, alert rules, or runbook steps. For each change give an owner, linked evidence, and a verification or replay check.
