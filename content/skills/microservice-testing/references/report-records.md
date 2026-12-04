# Testing report records

Start with the scope, baseline, target or observed environment, and dependencies. Give each case or experiment an addressable record.

```markdown
<a id="gate-<slug>"></a>
### <Observable behavior>

- **Sources** — [Operation](../design/index.md#op-example), [Contract](../design/index.md#int-example)
- **Setup and action** — <level, fixture, dependent services, and test action or injection>
- **Expected** — <observable result, forbidden state changes, and threshold if applicable>
- **Status** — <Planned, Passed, Failed, Blocked, Skipped, or Inconclusive>
```

Use Planned for strategy and unexecuted cases. In a run, add the actual command, working directory, exit code or runner result, observed result, and evidence link for each executed case. A suite's successful exit does not establish which cases ran. Use the per-case result and observations to determine status. For shared invocations, link each case to the common run record and its specific evidence. Use Inconclusive when execution yields measurements or observations without enough evidence to judge the stated condition. Keep a blocked or skipped case's reason with its status.

For an observed failure, give it a `finding-<slug>` anchor and link the failed gate and originating contract. Describe the condition, expected and observed difference, and evidence. The links should let a reader recover the exact command and the relevant upstream requirement or operation. Explicitly label deliberately faulty controls and identify real and simulated dependencies, including what the fixture cannot establish. Keep full run evidence free of secret values and private payloads.

## Bundle format v1

Write narrative and evidence records in Markdown. The manifest at the same root uses integer `schema_version: 1`, `kind: plan` or `evaluation`, a stable `application_id` matching `app-<slug>`, an environment slug or `null`, an `inputs` array of bundle-relative sources or URLs, and an `artifacts` array of unique relative paths to existing files inside the bundle. Use lowercase alphanumeric slug segments separated by hyphens. Include `index.md` in `artifacts` and omit the implicit manifest itself. Check containment and uniqueness after resolving paths, including symlinks. Omit `mode`. An empty `inputs` array is valid for a source-free experiment. Keep commands, statuses, run conditions, and records in Markdown. Check upstream links to their intended paths and anchors separately.
