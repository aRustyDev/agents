# Implementation plan

Start with the target outcome, in-scope operations and environment, and links to the design baseline. Trace each affected operation from trigger to observable result. Follow authoritative writes, transactions, contracts, and failure behavior into implementation work. For async flows, give publication, derived writes, retries, and delivery settlement their source-defined order and ownership. Use the planned deployment, permissions, compatibility and migration constraints to expose work that must precede a release.

## Task records

Create one record per independently verifiable deliverable. Sequence prerequisites first and identify work that can proceed in parallel. Link each task to the upstream requirement or decision it implements or investigates. When a seam index has no corresponding record anchor, cite the requirement or decision in its actual source section and link to a related operation, contract, or service record when helpful. Use a service or team owner only when the source assigns that responsibility. Leave unknown ownership open.

```markdown
<a id="task-<slug>"></a>
### <Action and bounded outcome>

- **Sources** — [Requirement](../design/index.md#req-example), [Decision](../design/index.md#dec-example)
- **Sequence** — <stage or relative order>
- **Depends on** — <linked task or gate IDs, or None>
- **Owner** — <established owner or Open>
- **Deliverable** — <specific code, configuration, migration, test, or evidence>
- **Acceptance** — <observable outcome under named conditions and how to verify it>
```

Use acceptance checks that follow the actual contract. For example, when a worker's progress signal can remain healthy while admission is suspended, make readiness and health separate observations. Establish a running baseline, induce the applicable readiness loss, observe admission pause while the heartbeat continues, then restore readiness and verify that admission resumes. Include documented prerequisites and test each independently when feasible. Choose measurements grounded in the design and record any threshold that still needs agreement.

## Gate records and release work

Make provisional decisions and material evidence gaps visible. Use a discovery task if someone can gather evidence or narrow options. Use a gate when the resulting decision or proof must exist before dependent work or a release can proceed. Every gate's **Sources** must directly link to at least one governing upstream `req-` or `dec-` anchor. If the relevant source has no explicit requirement or decision anchor, link the section that states it or link the file and name the specific section or lines. Supplement that citation with contracts, operations, or deployment evidence where useful. Link the evidence-producing tasks and the work the gate blocks. Give the pass condition, decision owner if known, and what stays blocked while the gate is open. Record completion only with source evidence.

```markdown
<a id="gate-<slug>"></a>
### <Decision or verification gate>

- **Sources** — [Release requirement](../design/index.md#req-independent-releases)
- **Depends on** — <linked evidence-producing tasks or gates, or None>
- **Evidence to proceed** — <test result, decision, or approval and its pass condition>
- **Blocks** — <linked tasks or release step>
- **Decision owner and status** — <established owner or Open, and status>
```

For changes that require rollout or rollback, create tasks or gates for the material steps. Name the enablement order, verification signals, stop conditions, and recovery action. For a stateful change, account for data already written, compatibility of prior versions, and replay, backfill or restore as applicable. Mark recovery feasibility as a gate if the design has yet to establish it.
