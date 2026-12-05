# Workflow planning reference

The workflow planning skill owns the CI caller, lane declaration, aggregate
gate, and workflow index. Lint, test, docs, Docker, Cargo and other specialists
own their workflows, configuration and commands. Record unresolved handoffs
instead of inventing a command or workflow.

## Plan lanes

Inventory the default branch, existing events and workflows, required check
names and producers, package roots, commands, toolchains, runners, services,
and shared inputs including lockfiles, toolchain configuration and local
actions. A lane is independently selectable. Give each lane a stable ID,
caller job, reusable workflow path, displayed check name, events and path
scope, command and working directory, permissions, input and artifact
handoffs, concurrency, prerequisites, and whether the gate evaluates it.
Identify each planned matrix cell with a stable lane-local ID.

Use the same declaration to generate or review the index and wire the caller.
The table pairs the reusable workflow path with the job ID in the caller;
that ID is not necessarily a job inside the reusable workflow. Inventory the
called workflow's actual job IDs and displayed check names separately when
needed for review or required-check migration; do not infer them from the
caller ID.
The index generator owns only its marked table. Keep handwritten material and
standalone workflow entries outside those markers. If an existing index lacks
one unambiguous marker pair, block automatic regeneration and resolve its
ownership through a reviewed edit; do not replace the document.
Each gated lane must resolve to a static caller job and the gate's `needs`.
On pull requests, calculate one expected or excluded decision per configured
lane before executing jobs. An exclusion includes a reason. A selected matrix
includes its exact planned cells. Missing, duplicate, unknown, or conflicting
lane decisions are errors.

For a pull request, compare the merge base and event head. For a push, compare
the before and after commits. Evaluate deleted files and both paths of a
rename, including shared inputs for every consumer. If revision availability,
rename information, or complete path coverage cannot be proven, select every
applicable lane and record the reason. A changed Git submodule records only a
gitlink in the parent repository, so its nested changed paths are unknown and
the selector runs all applicable lanes. Manual and merge-queue runs select all
applicable lanes. Recursive path components can match zero directories; when
their evaluation reaches the selector's bounded expansion, it runs all
applicable lanes and records the fallback reason.

Lane paths follow a deliberately bounded subset of [GitHub's path filter
syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#filter-pattern-cheat-sheet):
`*` matches within one directory, `**` crosses directories, `?` makes the
preceding literal or character class optional, and `+` repeats it one or more
times. Simple ASCII alphanumeric classes and ranges are supported. Escape
literal special characters with `\`. Unlike the previous Python `fnmatch`
behavior, a single `*` does not cross `/`; use `**` for nested paths.
Ordered negation, extended globs, malformed classes, ambiguous escapes, or
quantifiers on wildcards or separators are not interpreted. If any applicable
lane uses such a pattern, or evaluation exceeds a work limit, the selector
selects every applicable lane and records why, even if another pattern matched.

Keep the entrypoint active
for docs-only and out-of-scope changes: do not put `paths` or `paths-ignore`
on the caller's `pull_request` or `push` trigger. Configure the PR activity
types explicitly to include `opened`, `synchronize`, `reopened`, and `edited`,
so a base-branch retarget
recalculates selection and checks the new merge checkout. GitHub also emits
`edited` for title and body changes, so those edits rerun the caller too. The
default PR event types and the list-only trigger form omit `edited`; the
wiring check blocks those caller forms. Preserve unrelated incumbent
workflows and route any trigger changes to their owner for review. The wiring
check takes the repository's
reviewed default branch, rejects tag-only pushes and cannot prove branch
coverage through ordered exclusions, `branches-ignore`, or default branch
names containing GitHub glob metacharacters; use an explicit literal
default-branch inclusion or an unfiltered branch trigger. Record
selection commits separately from the SHA actually checked
out and tested. For a pull request, require the checked-out tested commit to
have exactly the event's base and head commits as its ordered parents. GitHub
can deliver an `edited` event for a retarget while `GITHUB_SHA` still names
the previous synthetic merge; fail the selector and gate rather than reporting
success for the wrong checkout. Wait for GitHub's PR merge ref to refresh and
trigger a fresh PR event, such as another title edit. Rerunning the stale run
may retain its original event SHA. This checks coherence with the event snapshot,
not whether the PR or base changed after the event. Push and merge-group
checkouts must match the event's after SHA and merge-group head SHA respectively;
a branch-deletion push has no commit to test and fails closed. A manual run
checks its checkout but has no equivalent event SHA binding. Ordinary
pull-request CI can test GitHub's synthetic merge commit. The caller must include `pull_request`, `push`, and
`workflow_dispatch`; include `merge_group` when a merge queue is selected.

## Gate and evidence

The gate evaluates direct dependencies after failures and skips. An expected
job must succeed, and an expected reusable workflow must additionally return
an explicit passing verdict. Each matrix cell emits a completion record only
after its required steps succeed. The reusable workflow's verdict checks that
the current attempt has exactly one successful record for every expected cell.
Each record identifies the lane, cell, verified checkout SHA, run ID and run
attempt. Include the attempt in evidence artifact names. Reusable workflow
matrix outputs alone do not provide every cell's result.

The selector, expected lane verdicts, and matrix records must agree on the
current run, attempt and tested SHA. Missing, duplicate, conflicting, failed,
skipped or cancelled expected evidence fails the gate. A whole-run
cancellation provides no passing evidence. If a partial rerun leaves missing
or prior-attempt evidence, report the affected lane or cell and instruct the
maintainer to use **Re-run all jobs**. Show expected and excluded lanes and
reasons in the run summary.

Each passing lane verdict must include `cells` containing exactly the selected
cell IDs in declaration order. The matrix verifier emits the list only after
checking all those records, and the gate compares it to the selected plan.
A singleton workflow must likewise identify its single verified cell. Verdicts
from older producers without `cells` fail closed; update and review those
producers together with the gate, then rerun all jobs to obtain new evidence.
This check catches an accidentally narrowed matrix input; it does not prove that
an untrusted workflow actually ran its claimed commands.

## Existing checks and protections

Reuse a unique equivalent existing lane and its displayed identity. When a
required check is being replaced, record its trigger, displayed name,
producing app if pinned, and rules requiring it. Keep it reporting while a
separately identifiable replacement proves itself on configured PR and
merge-queue events. Give the repository configuration owner the actual
replacement identity and run links. That owner performs an explicitly
requested cutover and verifies read-back before the old trigger is retired.
Unreadable requirements, collisions, ambiguous matches and pending cutovers
block dependent edits. An independent lane with complete wiring can proceed.

Inventory both check runs and commit statuses, their displayed context names,
actual producers, and any app source pinned by a branch rule or ruleset. A
check run and a commit status with the same required name must both pass;
duplicate job names across workflows can also make required-check results
ambiguous. Choose a distinct replacement identity and block a migration if its
source or name cannot be verified. Confirm actual emitted contexts on the
protected events rather than inferring them from a job ID. See GitHub's
[required-check troubleshooting](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks)
and [protected-branch guidance](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches).

Use job-scoped permissions, timeouts, read-only fork PR checks, and maintained
actions pinned to full commit SHAs. Cancel superseded read-only PR runs per
PR. First-run discovery, builds, tests and dry runs omit `environment` and
deployment secrets. Initial setup changes no required checks. Before proposing
a required check, collect actual check-run identity and links demonstrating a
pass, intentional exclusion, and real failure on each configured event.

## Verification

Validate the skill and rendered workflows with the repository's checks and
`actionlint`. Exercise greenfield and incremental adoption, unique and
ambiguous existing check matches, and an unchanged second preview. Test a
docs-only change, deletion, cross-package rename, shared input and unavailable
base; the last must select all applicable lanes. Test malformed declarations,
missing or failing cells, incorrect checkout SHA, skipped expected jobs and
mixed attempts; each must fail the gate. Confirm that a full passing rerun
produces complete current-attempt evidence.

Approved design: [workflow plan](https://github.com/aRustyDev/agents/issues/842#issuecomment-7235413660)
and [shared interfaces](https://github.com/aRustyDev/agents/issues/859#issuecomment-7234750389).
