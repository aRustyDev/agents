# Publish and sync GitHub roadmap issues

Draft one issue for each verifiable unit of work. Give it a stable work ID, concise title, milestone, local phase-plan paths, linked inventory IDs, scope, observable acceptance, blockers, and issue metadata. Review outgoing titles and bodies for private material and secrets. Keep references to separately managed external prerequisites in the issue body and local index.

## Manifest

Store the publishable rows in `docs/github-issues.json`. Populate `repository` only for an explicitly selected issue destination. `milestone` is the GitHub milestone's exact title. `phase_plans` lists existing paths relative to the plan root. The body is the complete plan-managed Markdown. Describe the paths and each issue's contribution when helpful. The helper validates and reports the paths.

In the top-level `milestones` object, key each new GitHub milestone by its exact title. Give it a nonempty Markdown `description` drawn from the milestone hub's objective and exit gate. Prefer a `due_on` date in `YYYY-MM-DD` format when there is a credible target. Omit `due_on` when the schedule is open. An older manifest can still reuse an existing milestone by title without a `milestones` entry. If the destination has no matching milestone, apply requires the description before making remote writes.

```json
{
  "schema_version": 2,
  "slug": "chook0f",
  "repository": "aRustyDev/cHook0f",
  "milestones": {
    "Prototype": {
      "description": "## Objective\n\nExpose scoped delivery history.\n\n## Exit gate\n\n- Event lists include recent zero-match events and exclude foreign events."
    }
  },
  "issues": [
    {
      "id": "W-010",
      "title": "Implement scoped event and attempt history",
      "body": "### Acceptance criteria\n\n- **AC-010 — List a recent zero-match event.** Seed 101 own events with distinct receipt times including a recent zero-match event, plus one newer foreign event. List the application's events. Expected result. Response contains the latest 100 own IDs in descending receipt order, including the zero-match ID and excluding the foreign ID",
      "milestone": "Prototype",
      "phase_plans": ["phase/01-prototype/f-005-event-and-attempt-history.md"],
      "blocked_by": [],
      "type": "Feature",
      "labels": ["enhancement"],
      "fields": {
        "Priority": "High",
        "Uncertainty": "Medium",
        "Complexity": "High"
      }
    }
  ]
}
```

Use `"schema_version": 2` for every new roadmap manifest. Preview and apply require a nonempty type, at least one label, and all three named fields on every version 2 row. Choose the exact enabled repository issue `type` and exact repository `labels`. Use `Feature` for a delivered feature and `Task` for implementation support, studies, verification, or operations when those types exist. Use other enabled types where the work fits. Choose labels for the subject or kind of work from the repository's existing taxonomy.

Set native single-select `fields` using the owner's exact options for `Priority`, `Uncertainty`, and `Complexity`. Base Priority on milestone gates, dependency impact, and urgency. Base Uncertainty on unresolved implementation choices and evidence gaps. Base Complexity on the changes and integrations needed. Use the issue scope and inventory estimates to choose values. Verify definitions on the destination before applying. Report unavailable types, labels, fields, or options. Changes to the owner's definitions require separate authorization.

Unversioned manifests and explicit version 1 manifests retain their earlier validation and can omit `milestone`, `phase_plans`, `type`, `labels`, and `fields`. Omitted metadata stays unmanaged. An omitted milestone leaves the GitHub assignment alone. An explicit `null` requests removal of a verified plan-managed assignment. Use milestone strings for active planned work. Blocker IDs must exist in the same manifest, and the desired graph must be acyclic.

### Component manifests and paths

Keep `slug` as the issue ownership key. The helper derives the URL and pushed-tree path from the manifest’s directory beneath `.agents/plans/`. A manifest at `.agents/plans/mapi/kratos/docs/github-issues.json` keeps the slug `mapi-kratos`. Its `phase/…` paths resolve under `mapi/kratos/`. Application issues can also list a component phase relative to the application manifest, for example `zitadel/phase/00-baseline/c-002-identity-adapter.md`. Keep the original tracking issue in its owning manifest.

## Preview and apply

Use Python 3.9 or newer on POSIX. A plain invocation validates and previews the desired work, including each issue’s title, outgoing managed Markdown in `body`, milestones, phase plans, and issue metadata, without opening the publication journal or calling GitHub.

```bash
python3 <skill-directory>/scripts/publish_issues.py <plan-directory>/docs/github-issues.json
```

For an authorized sync, add `--apply --repo OWNER/REPO`. Match the manifest destination and use existing `gh` authentication. For an Enterprise destination, use its full host and the already selected matching GitHub CLI host. Keep one publisher per plan and use the same directory and journal for retries. Failed requests can commit remotely. Verify an unresolved issue is absent before using `--retry-missing W-001`. The helper also scans for the marker again.

- Keep the stable work marker and resolved issue number, including for closed issues. Reuse exact milestone titles, including closed milestones. Preserve the description and due date on reused milestones. Read back the Markdown description and any supplied due date after creating a milestone. Report ambiguous matches and readback discrepancies. If a previously verified milestone was renamed, keep its number and report the mismatch. Read back the issue title, managed Markdown, assignment, type, labels, native field values, and native blockers. Record verified numbers and discrepancies in the local issue index and milestone hubs. [GitHub milestone API](https://docs.github.com/en/rest/issues/milestones#create-a-milestone)
- On a verified baseline, update the plan title, marked body section, and managed milestone assignment. Compare the managed Markdown with normalized line endings. Preserve external text and its original line endings, human annotations, state and assignees. If a person changes a previously verified field where it differs from the desired plan, keep their edit and report the conflict. Review conflicts before deciding how to incorporate them. Coordinate edits to the same fields during a sync because GitHub applies issue patches after the helper's read. Preserve issue numbers when moving work to a different milestone.
- Apply metadata using the types enabled for the destination repository, existing repository labels, and the owner's native field IDs and option names. Add the listed labels and preserve other labels. Keep human edits to the type or native fields and preserve removals of previously verified labels. Report differences by work ID and metadata name. Discover types through the repository issue-types endpoint. When native fields are requested, query the destination repository’s inherited single-select fields and option IDs using the authenticated collaborator’s access. Report missing fields, options or discovery permissions before writing issues. [GitHub repository fields](https://docs.github.com/en/graphql/reference/repos#repository) [GitHub repository issue types](https://docs.github.com/en/rest/repos/issue-types#list-issue-types-for-a-repository)
- For marker-only issues from the old publisher, pass `--previous-manifest <last-verified-manifest>` when available. Use the last verified version for the same slug and repository. The helper compares legacy text with that version before replacing it. An edited legacy body is kept and a new managed section can be appended. Without a known earlier title, a differing title is kept and reported. Do not pass an unverified draft to establish ownership.
- Apply and verify new blocker links and retry unconfirmed additions. If a previously verified link disappears while the plan still requests it, preserve the removal and report the affected work IDs on each sync. To resolve the difference, adopt the removal in the plan or restore the link in GitHub. The journal retains ownership of a plan-created blocker during its absence so a later roadmap revision can remove a restored link. A blocker first added by a person keeps its original ownership. Remove a stale link only if recorded as managed in the journal or declared in that last verified manifest. Preserve and report other native blockers, including foreign or human-managed blockers. Issue removal from the manifest leaves the GitHub issue available. Keep the publication journal so reruns can track field baselines and link ownership.

A second identical sync should have zero remote writes. A nonzero result identifies failed or conflicting fields and unverified blocker changes. The JSON report retains verified issue URLs and milestone matches even if other work needs reconciliation. Use them to update the local index without representing unresolved fields as synchronized.

## Push the roadmap before syncing phase links

Use this workflow when the user asks to push the roadmap. Confirm the destination from the request or the previously established plan destination. Use the selected branch in that repository. When there is no branch preference, use its default branch if direct push is authorized, or the agreed review branch.

1. Make sure each issue's `phase_plans` lists the plans that implement it. Keep a copy of the last verified manifest if needed for earlier issue ownership, and keep the existing publication journal. Generate the linked manifest from the working draft. Preparation can adopt a standalone legacy phase link. It keeps mixed-link bullets and fenced examples intact when adding the managed list. The command prints JSON without contacting GitHub or changing the source file.

   ```bash
   python3 <skill-directory>/scripts/publish_issues.py <plan-directory>/docs/github-issues.json \
     --prepare-phase-links <branch> > <temporary-manifest>
   ```

2. Replace the working manifest with the prepared JSON. It records `roadmap_branch` and adds a rendered link for every listed phase plan in the managed issue body. Run the local preview and book checks, then commit and push the roadmap under `.agents/plans/<slug>/`, including that exact manifest and its phase files. Keep the transient publisher lock out of commits.
3. After the push succeeds, run the normal authorized `--apply --repo OWNER/REPO` from the roadmap checkout. The publisher resolves the branch in the destination repository through GitHub, checks the pushed commit for the manifest and every phase file, and compares the committed manifest with the snapshot used for the issue writes. This branch and manifest check also runs for a prepared roadmap with zero issues. Fetch the branch into the checkout if the pushed commit is unavailable locally. A failed check stops publication and identifies the mismatch. [GitHub reference lookup](https://docs.github.com/en/rest/git/refs#get-a-reference)
4. Check that the apply report marks `roadmap.status` as `verified`. The report shows the observed branch commit and each issue's phase-plan URLs. For each issue with phase plans, the publisher checks the raw managed text and each clickable phase-plan URL in GitHub’s rendered HTML. It reports missing URLs and rechecks the branch after syncing issues. The links point to the branch so they follow file updates. Preserve any human edits and report conflicts or missing targets. Record the verified issue index and publication journal with the roadmap when they change. [GitHub issue body representations](https://docs.github.com/en/rest/issues/issues#get-an-issue)

### Publish links on existing application and component issues

For a combined roadmap, prepare **each owning manifest** for the same branch, in its application or component directory. Preview each prepared manifest. Commit and push them together with their phase files and existing journals. The helper recognizes contiguous lists of the declared phase paths and MaPi’s previously published direct links. The [MaPi crosswalk](examples.md#mapi-application-roadmap) shows how to determine which issue owns each handoff.

When the authorized change is to link existing issues, use the link-only option on each prepared manifest. For example, after publishing MaPi’s application and five component manifests:

```bash
plan=.agents/plans/mapi
for owner in "$plan" "$plan"/{zitadel,hydra,kratos,keto,talos}; do
  python3 "$publisher" "$owner/docs/github-issues.json" \
    --apply --links-only --repo aRustyDev/MaPi || exit 1
done
```

Here `publisher` is the path to the skill’s `scripts/publish_issues.py`. Run without `--apply` for a local preview. Link-only sync checks every work marker and recorded issue number in that manifest before sending updates. It patches only phase links in verified managed bodies. A missing issue, ambiguous marker or conflicting body is reported for reconciliation. Existing issues keep their state, owner, milestone and metadata. Native blockers are read back, including cross-workstream blockers in `preserved_blockers` as native issue IDs. Keep both ends’ repository issue numbers in the application dependency register. Apply authorized dependency changes separately.

Check the returned commit, per-issue URLs and verified status for every manifest. Link-only verification checks the target paths in the published Git tree, GitHub’s rendered anchors and the text surrounding the managed section. Retain the updated journals after verification. An identical second link-only sync should issue zero remote writes.
