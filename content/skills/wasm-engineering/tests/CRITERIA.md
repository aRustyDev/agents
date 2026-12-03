# Workflow review criteria

Assess a single workflow, host, and artifact lane at a time. Identify the source target and versions, immutable artifact or hash where available, runtime settings, starting request, route opened, and expected and actual observations. Relative coverage helps prioritize improvements. An absolute pass depends on the result required by that lane.

## Evidence grades

| Grade | Meaning |
| --- | --- |
| **R** | Recorded executable evidence. The named lane has a reproducible example or probe and an observed result for the scoped assertion. Cite the receipt or the recorded probe, including exact versions. |
| **G** | Actionable guidance. The skill leads to a version-scoped decision or procedure with a concrete verification step. Execution evidence for that lane is still needed. |
| **P** | Partial. Relevant guidance or an adjacent receipt exists and a material part of the lane is still missing. Name it. |
| **Gap** | In-scope outcome with no actionable skill route or meaningful evidence. |
| **N/A** | The lane has no applicable outcome for this workflow. Keep it out of scores and totals. |

Assign `R` to the assertion the receipt exercises. For example, validating a Wasm binary exercises inspection, and starting it with matching imports exercises host integration. A local rehearsal can record a rollback procedure for a local Worker. Hosted rollback needs its own observation. Give failures, unavailable prerequisites, and missing evidence an explicit outcome in the review.

## Asset rubric

Score each applicable criterion independently on a 0–3 scale. Use `N/A` when a criterion adds no useful evidence for the task and explain why.

| Criterion | 0 | 1 | 2 | 3 |
| --- | --- | --- | --- | --- |
| Script or tooling support | Absent | Tool named | Versioned command with inputs and outputs | Runnable wrapper or repeatable command checks success and a relevant failure |
| Templates or data contracts | Absent | Shape described | Reusable fixture, schema, or sample config | Reusable asset with required fields and demonstrated validation or expected output |
| Reachability via progressive disclosure | Route missing or broken | Manual search needed | Applicable guidance and runnable asset reachable through named links | Core decision clear at entry, applicable detail and runnable asset accessible without unrelated reading |
| Discoverability | Route has no recognizable cue | Wording assumes implementation terms | User intent and host/artifact can be matched from entry | Fresh agent selects the positive route and sends the nearby control to its own route |
| Examples | Absent | Explanatory snippet | Runnable fixture with prerequisites and expected results | Versioned receipt confirms a meaningful positive outcome and an applicable edge or negative case |
| Runbooks, playbooks, and process guides | Absent | Fragmented notes | Ordered steps with decision points and completion conditions | Includes a verified checkpoint or rehearsal and a clearly scoped handoff or stop condition |
| Troubleshooting and recovery | Absent | Generic advice | Reproducible symptom, diagnostic, and corrective action | Observed failure followed by verified recovery, or a test of the intended stop when recovery is inappropriate |
| Scope, provenance, and evidence | Absent | Source or version mentioned | Named host, target, versions, and authoritative source or receipt | Versions and outcomes independently checkable with preserved evidence and explicit limitations |

Report useful per-criterion results as a vector. If a summary is needed, divide earned points by three times the applicable criterion count and carry the underlying evidence grade alongside it. A high asset score does not substitute for a missing execution receipt. This lock captures the baseline evidence grades. Numerical scores require completing the review for the selected lane.

## Route and result checks

- For primary Workers tasks, require the applicable guide to be one link from `SKILL.md`. Follow its commands to a fixture and expected result. For secondary workflows, record the actual links and flag detours or misleading labels.
- Use a fresh session for agent selection tests. Treat document-link verification, search retrieval, prompt selection, and runtime execution as distinct evidence.
- Match artifacts by kind and exact settings. Distinguish authored WAT, core Wasm, JavaScript glue, packaged Workers, WASI commands, native components, and jco-generated JavaScript with core modules.
- Keep checks semantic. Match error category, named import, status, state transition, or numeric contract. Pin a runtime when a specific diagnostic string or host flag is part of the check.
