# Delivery roadmap

Read each source plan's tasks, gates, acceptance outcomes and dependencies. Apply supplied delivery constraints and cite where they came from. Identify records by plan path plus anchor, since different plans can use the same ID. Preserve those IDs in links.

1. Trace dependency edges from each prerequisite to the task or gate that waits on it. Include cross-plan edges and constraints. Use a gate's listed blocked work to confirm the corresponding dependency. Keep missing, ambiguous, or externally unresolved prerequisites visible with their affected work and the evidence needed to resolve them.
2. Check the graph for cycles before sequencing. Show each affected chain with its linked tasks or gates and mark it blocked until a dependency is resolved. Carry blockers through to affected downstream milestones. Sequence independent work where possible.
3. Group existing work by deliverable or release outcome. Derive milestone order from task and gate dependencies, including cross-plan edges. Keep the task-level edge visible when it determines milestone order. Split a group when dependencies require an intervening milestone. Work inside a milestone still follows its source dependencies.
4. Link each carried task and gate to its plan record. If only part of a plan is in scope, state the boundary and keep prerequisites visible. Keep open gates and acceptance evidence in view. Leave dates and owners open unless supported by the plans or delivery constraints.

```markdown
<a id="mil-<slug>"></a>
### <Deliverable or release outcome>

- **Sequence** — <order, parallel stage, or blocked>
- **Tasks** — [Task](../plan-a/index.md#task-example)
- **Gates** — [Gate](../plan-b/index.md#gate-example)
- **Depends on** — <linked milestones and the source task or gate edges that require them>
- **Exit evidence** — <observable outcome grounded in task acceptance and gate evidence>
- **Owner and date** — <source-supported values or Open>
```

Add an unresolved dependencies and cycles section when needed. Cite the source of each issue, link the affected records and milestones, and state what would unblock the work. List the members of a cycle in dependency order. Keep the blocked work in view without assigning it a delivery date or treating its prerequisite as complete.
