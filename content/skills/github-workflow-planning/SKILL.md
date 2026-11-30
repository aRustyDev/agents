---
name: github-workflow-planning
description: Plan and incrementally set up GitHub Actions CI workflows, lane selection, a reporting gate, and a workflow index for a repository. Use for new repositories or existing workflows that need additional checks while preserving their check identities and protections.
---

# GitHub workflow planning

Produce a reviewable workflow contribution for the requested repository. Use the
same inputs and return the same contribution whether invoked directly or by
`repo-init`. Read [the planning reference](references/workflow-planning.md)
before selecting lanes, reconciling existing checks, or using the CI assets.

## Workflow

1. Identify the target repository and default branch. Inventory package roots,
   intended and detected stacks, project commands and working directories,
   toolchains, services, workflows, events, check names, and required check
   producers. Record each fact's source. Explicit maintainer selections take
   precedence over detection.
2. Determine applicable lanes and their shared inputs. Ask the appropriate
   specialist for callable workflow paths, job and cell IDs, event and path
   scopes, permissions, commands, and artifact contracts. If an input is
   missing, identify its owner and which edits it blocks. Do not wire a lane
   to an absent workflow or an invented command.
3. Compare existing workflows by trigger, command, scope, permissions and
   check identity. Reuse a unique equivalent lane. Mark multiple candidates
   blocked until the maintainer selects one. Preserve incumbent required
   checks until the repository configuration owner verifies an authorized
   cutover.
4. Prepare the CI caller, lane declaration, reporting gate and workflow index
   using this skill's assets. Map each applicable gated lane to a static caller
   job and gate dependency. Validate the complete declaration and run the
   checks described in the reference. Use maintained public actions pinned to
   full commit SHAs and least privilege.
5. Return the contribution record described below for review. Re-read source
   facts and destination edits before applying approved changes. Preserve
   handwritten content and unrelated configuration. Repeating an identical
   approved selection must yield an empty diff.

For build, security, preview, deployment, and stage integrations, read the
[wrapper guide](assets/wrappers/README.md), [stage guide](assets/stage/README.md),
and [deployment dry-run discovery guide](assets/dry-run/README.md).
Keep target credentials and environment-bound jobs disabled until the environment
and release owners have provided and verified the controls those assets require.

## Contribution record

For each edit, record the capability ID, owner, template ID and variant,
input values and origins, asset path, repository-relative destination and
scope, current and proposed values, prerequisites, verification command and
working directory. Use one status: `create`, `reuse`, `edit`, or `blocked`.
For blocked entries include the decision, responsible owner, and dependent
edits. For workflows also include event, lane ID, displayed check name,
permissions, inputs, and produced artifacts. Route changes owned by another
skill to that owner as an explicit handoff.

Initial setup reports CI results and adds zero required checks. A later
required-check change belongs to repository configuration and follows the
observed-check cutover described in the reference.
