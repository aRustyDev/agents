# Planning artifacts

## Keep the reference and stable IDs

Write `.agents/plans/<foo>/` in the selected writable project. Inspect applicable `AGENTS.md` and existing plans before writing. Derive the default slug from the target application, falling back to the source. Use lowercase letters, digits and single hyphens. Keep an upstream-only checkout as evidence. Preserve existing edits and stable feature, capability and work IDs.

Prepare `FEATURES.md` (`F-001` style), `CAPABILITIES.md` (`C-001` style), and `docs/assessment.md`, `docs/conversion-map.md`, `docs/source-spec.md` and `docs/telemetry.md`. Each inventory row records the evidence, reciprocal feature or capability IDs, complexity and t-shirt size, unknowns, prerequisites, blockers and links to milestone-specific plans. Show deferred items and their blockers. Use bounded study work for unresolved feasibility. A preparation-only run can propose allocations before creating phase plans.

## Milestones and phase plans

- `ROADMAP.md` presents the target, scope, compatibility boundaries and milestone progression. Default to **PoC → Prototype → MVP → Production**. `PLAN.md` records the target data flow, important decisions, critical path, test strategy and staged rollout. Link through to the milestone hubs.
- Use `milestone/<NN>-<name>.md` for each milestone, starting with `00-poc.md`. Give each hub an objective, measurable exit gate, dependency-ordered issue sequence, and links to its phase plans. Make cross-milestone blockers visible and identify what can start independently.
- For each feature or capability receiving work in that milestone, write `phase/<NN>-<name>/<stable-id>-<slug>.md`. Use lowercased IDs in paths, for example `phase/01-prototype/f-005-event-and-attempt-history.md`. State what the milestone delivers, the upstream evidence or prior phase it builds on, implementation steps, observable acceptance evidence, and supporting issues and blockers. Link back to the inventory and milestone and to the same item's other plans. Create a plan for a scoped feasibility study with a real deliverable, issue and exit criterion. Omit phase files for milestones with no work on that item.
- `docs/github-issues.md` indexes work IDs, issue URLs, milestone, phase-plan links and blockers. Record verified issue metadata and any discrepancies there. Include already published plan-owned work when the user authorizes a sync. Preserve verified links to any separately managed work in the index and phase plans. See [GitHub publication](github.md).
- `README.md` provides navigation. `AGENTS.md` tells implementers where to update the reference pin, inventory, acceptance evidence and issue links. Retain existing local instructions.

## Combine component roadmaps

Start with the application and component manifests, journals and current GitHub issues. A work ID such as `W-001` belongs to its manifest slug. Preserve the registered slug when nesting a component directory. Keep existing issue numbers, completed evidence, in-flight owners, milestone assignments and acceptance cases with the workstream that owns them.

Give each application milestone an objective and an observable **composed** exit test. In a crosswalk, link the application gate, the component milestone or phase supplying the evidence, and the existing issue that accepts the handoff. Show which work can start in parallel. Record hard dependencies as downstream issue, prerequisite issue and evidence needed for closure. Record elective scope and indirect dependencies separately. On an authorized dependency update, compare these pairs with GitHub’s native graph, check for cycles across the combined graph, apply missing required edges and read them back.

Link the component chapters from the application book’s `SUMMARY.md`. Keep one manifest and publication journal per owner. Run the book checks on each component’s inventory and on the assembled book for cross-component navigation. The [MaPi example](examples.md#mapi-application-roadmap) shows how the same component contributes evidence to several application milestones.

## Verify coverage and rendered navigation

For every in-scope compatibility promise, identify the pinned contract, the stable work ID of its tracking issue, and a named observable acceptance case with its setup, action and expected result. Link supporting phase plans as additional context. Step through the normal client entry points and required wire paths. Inspect cases separately when an issue covers several operations. Reusing one issue across linked inventory items gives traceability. Coverage still depends on the assertions. Compare with the [cHook0f history regression](examples.md#chook0f-event-list-regression).

For version 2 roadmaps, put the compatibility table in `docs/source-spec.md`. Keep its headers as shown and add evidence columns or link pinned sources in the Promise cell. Use a stable case ID such as `AC-010`. Link each tracking issue to its work-ID anchor in the issue index. Under an `Acceptance criteria` Markdown heading in each linked manifest body, write one bullet per case. Start the bullet with the ID, an em dash and the case name followed by a period. Follow the name with the table’s setup and action, in order, as complete sentences. End the item with `Expected result.` and the table’s full assertion. Copy the visible wording of all four fields so the reader of the issue can run the same test. Inline formatting, link destinations and prose wrapping can differ. Preserve every character of inline code, including spaces in request lines and JSON string values. Existing v2 tables without a Case ID column use the case name as the identifier. Unversioned and v1 manifests retain their earlier book checks. When the plan makes no compatibility promises, explain the scope and leave the table with headers only. At handoff compare the table with the source workflows to catch missing promises and check that the expected results would detect a regression.

```markdown
| Case ID | Promise | Tracked issue | Acceptance case | Setup | Action | Expected result |
| --- | --- | --- | --- | --- | --- | --- |
| AC-010 | Event history includes events with no delivery attempts | [W-010](github-issues.md#w-010) | List a recent zero-match event | Seed 101 own events with distinct receipt times including a recent zero-match event, plus one newer foreign event | List the application's events | Response contains the latest 100 own IDs in descending receipt order, including the zero-match ID and excluding the foreign ID |
```

Resolve each cited upstream release tag to its commit. Check every cited repository path, file and line range at that commit with a pinned checkout or Git object, for example by peeling the release tag with `git rev-parse '<tag>^{commit}'`, reading `git show '<commit>:<path>'`, and inspecting the cited range with line numbers. Confirm that the actual lines support the claim. Use commit permalinks in saved files. Record inaccessible evidence as unverified and keep the affected promise open.

Set `src = "."` under `[book]` in the plan-root `book.toml`. Set `create-missing = false` under `[build]`. Write a root `SUMMARY.md` that includes the roadmap, engineering plan, both inventories, all milestone and phase files, and the evidence chapters. Preserve useful legacy indexes as links to canonical chapters. Build to a temporary directory and check rendered chapter presence, local links and anchors. The bundled checker takes the plan root and built output paths. For v2 compatibility cases, it also uses `mdbook` from PATH to render the referenced issue bodies together in a temporary book with preprocessors disabled. It uses the roadmap’s HTML smart-punctuation setting for prose. Python 3.11 and newer include a TOML reader. On Python 3.9 and 3.10 the checker uses `tomli` or the copy bundled with pip. It reads visible list items under the acceptance heading, so examples and HTML comments cannot supply a missing case.

```bash
mdbook build --dest-dir <temporary-output> <plan-directory>
python3 <skill-directory>/scripts/check_book.py <plan-directory> <temporary-output>
```

Put the stable feature or capability ID in the first cell of each inventory row. In new inventories, declare the comma-separated milestone directory names in a `Milestones` column and link each corresponding phase file in a `Plans` column. List a scoped study in its milestone. Mark a wholly deferred row `Deferred` and record its blocker in the prerequisites column. Existing v2 inventories can retain their `Milestone plans` or `Milestone phase plans` column. A milestone named there with a study annotation, such as `MVP (feasibility study only)`, still needs the item’s MVP phase link. When milestone titles repeat, link each allocation to its own phase or identify it by its numbered directory name. A milestone mentioned inside another allocation’s parenthetical note does not declare additional work.

```markdown
| ID | Milestones | Plans |
| --- | --- | --- |
| F-005 | 01-prototype | [Prototype](phase/01-prototype/f-005-event-and-attempt-history.md) |
| F-010 | Deferred | Deferred |
```

Each milestone hub links directly to its plans in the chapter content. Each phase plan links to every manifest work ID allocated to it. Use its issue-index anchor or the published GitHub issue URL recorded in the sync journal. For separately managed work, link to the indexed existing issue or its GitHub issue URL. The checker verifies these chapter links and the version 2 compatibility table. Check the issue graph and compatibility or recovery evidence independently of those links. Fix broken or misleading navigation before handoff. Report any validation that remains blocked.
