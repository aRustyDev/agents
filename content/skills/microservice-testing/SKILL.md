---
name: microservice-testing
description: Design and run repeatable tests for microservice contracts, distributed behavior, resilience, and performance. Trace test cases and executed evidence to a design, seam inventory, contract, implementation, or experiment question.
---

# Microservice Testing

Start with the observable behavior or experiment question, the service or operation that owns it, the target environment, and the success criteria. Accept a design, seam inventory, contract, implementation, or question. Derive cases from the available evidence. Record missing behaviors, policies, and thresholds as coverage gaps.

## Trace the behavior

- Read the [bundle format](references/bundle-format.md). Validate supplied v1 bundles. Read a pre-v1 seam bundle through its original index and links. Keep existing IDs, Healthy and Ready display cells, and `seam:` markers intact.
- Follow the affected operation from its trigger through each interaction and authoritative state change to its visible result. Link cases to actual upstream requirement, service, operation, and interaction anchors. Cite the path and section for sources without record IDs.
- Carry forward the stable application ID or derive an `app-<slug>` from the application in scope. Record the environment the plan targets or the run actually used. Use an environment slug or `null` when none applies. Record any difference between the design and execution environments.

## Design or execute

- Use [functional coverage](references/functional-coverage.md) to select the test level and expose coverage gaps. Use [protocol testing](references/protocol-testing.md) for API and message boundary coverage.
- Use [distributed failures](references/distributed-failures.md) for state transitions, failure injection, operating criteria, and recovery. Use [workload design](references/workload-design.md) for profiling, benchmarks, and load experiments.
- For execution, use the implementation's existing runner or a repeatable isolated harness. Pin fixtures and injection points, reset state between cases, and identify real and simulated dependencies. Preserve exact commands, run conditions, and evidence. Report a blocked or skipped case with its reason and use observations to determine the status of executed cases. If every case is blocked or unexecuted, publish a plan with the blockers.

## Publish the bundle

1. Default to `docs/microservices/testing/plan/` or `docs/microservices/testing/run/` in the active workspace. Honor the requested destination. Reserve it before writing and use the first free numbered sibling starting at `-2` if occupied. Form relative links from the reserved path and preserve the input files.
2. Write `index.md` with a title that identifies the purpose. Use stable `gate-` anchors for cases and `finding-` anchors for observed failures. Reuse the same gate IDs for the same cases across plans and evaluations. Follow [report records](references/report-records.md) for evidence and handoff fields.
3. Publish `bundle.json` last. Use v1 `kind: plan` for strategy, cases, or gates and `kind: evaluation` for executed results. Include `index.md` and all generated evidence files in `artifacts`. When asked for both bundles, finish the plan and link the evaluation back to it.
4. Validate each bundle with `python3 <skill-dir>/scripts/validate_bundle.py <bundle>`. If Python is unavailable, check the [v1 rules](references/report-records.md#bundle-format-v1). Resolve local source links to files and anchors or cited sections. Cross-check each reported status against the case evidence. Report the actual bundle paths and any gaps that affect the result.
