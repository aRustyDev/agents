# Architecture and evaluation records

Begin `index.md` with the outcome, scope, source or baseline links, and any gap that limits confidence in the result. Organize supporting records around requirements, domains and state ownership, services, operations and interactions, deployment, operating criteria, and decisions as applicable. Include the fields that matter to the design and anchor records that later evaluations or plans can cite.

## Architecture modes

- **Current state.** Trace the operations that establish the architecture. Mark implemented or runtime evidence as observed, design-only statements as documented intent, and unverified claims as unknown. Distinguish the deployment configuration in a source revision from actual running placement. A store name, grant, or team label can suggest a writer or maintainer. Verify ownership through the responsible actor and its write path or record what is missing.
- **Refactor.** State the target constraints as anchored requirements with measurable acceptance where the source supports it. For each changed decision, record the prior decision or behavior, revised choice, reason, tradeoff, consequences, and revisit condition. Link relevant upstream `svc-`, `int-`, and `dec-` records directly. Carry forward valid record IDs and open issues. For a replaced record, link its predecessor and explain the change. Label revised behavior as proposed and identify compatibility, rollout, or recovery constraints that affect the design.
- **Greenfield.** Anchor requirements and trace decisions to them. State assumptions and their implications, including what would invalidate them. Propose deployable units and their responsibilities, data ownership, contracts, and operation through failure. Keep unverified platform, topology, team ownership, and thresholds explicit even when proposing useful logical or release boundaries. One deployable can satisfy the requirements.

For consequential records, use the following content as a guide:

| Record | Include |
| --- | --- |
| Requirement or domain (`req-`, `dom-`) | Observable outcome or constraint, relevant invariants, success measure if known, and source. |
| Service or block (`svc-`, `blk-`) | Responsibility and accountable owner, parent for a block, deployment and release unit, dependencies, and known or proposed state ownership. Trace authoritative and derived writes separately. Include background writers and broker settlement where relevant. |
| Operation or interaction (`op-`, `int-`) | Trigger, steps and actors, visible outcome, contract owner, protocol and schema or version, authorization, and relevant timeout, delivery, ordering, retry, idempotency, or settlement behavior. Explain what happens when a mandatory dependency fails or an operation completes partially. |
| Deployment | Environment, release and runtime units, placement and trust boundaries, shared infrastructure, and proven or proposed independent release and rollback. Record configuration and runtime evidence or the gap for material claims. |
| Operating criteria | **Healthy** gives the observable progress signal, failure condition, and response. **Ready** gives the admission prerequisites and what pauses or resumes. A worker may keep its heartbeat while a missing credential or dependency pauses polling. Keep unknown checks or thresholds explicit. |
| Decision (`dec-`) | Choice and status, linked requirements and baseline evidence, alternatives that affect the outcome, consequences, and conditions for revisiting. |

## Evaluation mode

Evaluate the supplied design within its scope. Tie every rating to actual records or to the specific evidence needed to rate the dimension. A design can substantiate its own stated behavior without establishing that it has been deployed.

| Dimension | Look for |
| --- | --- |
| Boundary and data ownership | Cohesive responsibilities, one accountable owner per authoritative state transition, and a clear treatment of derived state and shared writers. |
| Contracts and failure behavior | Participants, owned and versioned contracts, success and failure paths, and guarantees for retries or partial completion. |
| Independent deployment | Release units, compatibility during independent rollout or rollback, and constraints from shared state, dependencies, and coordinated changes. |
| Operability | Service-specific Healthy and Ready criteria, meaningful signals and failure responses, and the ability to diagnose and recover a stalled operation. |

Rate each dimension `2` (meets), `1` (partially meets), `0` (does not meet), or `insufficient evidence` (unscored). Use `0` for a demonstrated mismatch. Use `insufficient evidence` when the available evidence cannot justify a judgment. Report assessed coverage as scored dimensions out of four. If reporting a total, give its maximum over the scored dimensions and keep the unscored dimensions visible.

Anchor material findings as `finding-<slug>`. For each, describe the issue, severity and impact, affected dimension, linked evidence or missing evidence, and the recommended revision or evidence-gathering step. For a seam design, link affected service, interaction, and decision records when they exist. Prioritize recommendations by their effect on requirements and operations.
