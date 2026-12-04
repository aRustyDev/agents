---
name: github-environment-planning
description: Plan GitHub Actions deployment environments, protected identities, activation checks, and artifact handoffs for a new or existing repository. Use when adding or changing preview, dev, stage, production, or release environments.
---

# GitHub environment planning

Prepare an environment matrix and reviewable contributions from the repository
brief. Direct invocation and selection through `repo-init` use the same brief,
decision rules, and contribution records. When `repo-init` supplies the brief,
preserve its input sources and confirmed decisions. Return the specialist
contributions to the caller before it groups edits by destination and owner.

Read the [control reference](references/environment-controls.md) before choosing a role
or declaring its activation ready. Use [the matrix starter](assets/environment-matrix.md)
for the review output and offer a repository documentation destination only if
selected by the maintainer.

Use the [verification scripts](assets/scripts/README.md) as a reference for
repository opt-in and signed artifact evidence. Use the
[release protection policy](assets/release-protection/README.md) and
[admission-fence qualification](references/admission-fence.md) to inform
handoffs to the control owners. This skill produces a read-only plan.

## Plan

1. Identify the named repository and numeric ID, default branch, selected
   roles, provider targets, existing environments and workflows, trust and
   protection settings, reader access, and the source of every fact. Inventory
   names and scopes of required variables and secrets, never their values.
   Include existing required checks and preserve them during initial setup.
   For a repository not yet created, record the proposed name and creation
   owner and mark its numeric ID pending; continue the review plan, but block
   remote environment settings and activation until its ID is read back.
   When release is selected, ask the target maintainer to choose and confirm
   the trust, writer and authority arrangements described in the control
   reference, using already supplied decisions without asking again. Do this
   for direct invocation and `repo-init` alike; do not assume production or any
   writer category has already been reviewed. Do not assume the current
   operator's accounts or a particular cloud provider will be used.
2. Match each selected role to an existing equivalent environment and target.
   Reuse a unique compatible name such as `staging`; report drift as a scoped
   proposed edit. Ambiguous mappings, conflicting identities, unreadable
   policies, unavailable protection rules, or unprovisioned targets block the
   affected role with its responsible owner and dependent work.
3. Fill the matrix with the trusted controller and run ref, eligible source and
   artifact evidence, target, provider identity, minimum permissions, reviewer
   and ref rules, concurrency, repository opt-in, and evidence of activation.
   List secret and variable names, scopes, consuming jobs, and provisioning and
   rotation owners. Record access needed to verify each setting.
4. Keep discovery, build, tests, and dry runs outside GitHub environments and
   free of deployment secrets. Default real deployment and release-key access
   to disabled. Require a named-repository settings apply and read-back from
   the repository configuration owner before activation. Initial setup adds
   zero required checks. Any role with a missing or unverified control stays
   blocked; report the owner and the independently usable work.
5. Route workflow wiring and preflight requirements to workflow planning,
   environment and protection changes to repository configuration, serving
   revision proof to CI testing, and release eligibility and publication to
   release flow. Proposed edits owned by another skill are handoffs, including
   when that owner is not selected. No independently enforced rule, verifier,
   target, or provider credential is established merely by writing the matrix.
6. Re-read source facts and destinations before an approved apply. Preserve
   handwritten content and unrelated configuration. A repeated identical
   selection produces an empty second preview.

## Contribution record

For each contribution include capability ID `github-environment-planning`,
owner, template ID and variant, inputs and their origin, asset path relative to
the owning skill (such as `assets/environment-matrix.md`),
repository-relative destination when selected, scoped current and proposed
values, prerequisites, required access, verification command and working
directory. Give a concrete read-only verification command when the available
inputs identify one. Name the target repository and setting for remote changes.
Use the destination's owner as the contribution owner. Repository configuration
owns remote environment settings, including release secret scope and protection
settings. Record the person or team responsible for qualification separately in
the prerequisites when they differ from the destination's owner. Classify each
item as `create`, `reuse`, `edit`, or `blocked`. A blocked item identifies its
missing decision or evidence, the owner who can resolve it, and dependent
edits. Use this same record for the standalone and guided paths.

Writer, admission and recovery evidence gathering is defensive, read-only planning.
This skill does not change remote permissions or settings; approved settings work
is a handoff to the repository configuration owner.
