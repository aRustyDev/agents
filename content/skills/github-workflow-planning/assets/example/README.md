# CI caller example

This example illustrates one independently selectable test lane. Adapt it to
the target repository after inventorying its events, commands, workflow names,
required checks, paths, shared inputs, and supported runners. A real lane must
call its specialist-owned workflow and run the verified project command from
its documented working directory. The test workflow here is an executable
example, and is not a substitute for a selected specialist workflow.

To render the example in a scratch repository, copy `.github/ci-lanes.json`
and `.github/workflows/` into the matching paths at the repository root. Copy
`../repo-init-ci.py` to `.github/scripts/repo-init-ci.py`. Select the actual
default branch in `ci.yml`, replace the illustrative command and paths, and
remove `merge_group` from both the caller and lane events unless the repository uses a merge queue. Adjust lane
IDs, static caller jobs, gate `needs`, evidence keys, matrix entries, and the
workflow index together. Keep local reusable workflow paths under
`.github/workflows/`.

The caller includes `pull_request` activity type `edited` to rerun selection
after a base-branch retarget. Title or body edits also cause a CI run. An
existing caller using only GitHub's default PR activity types needs an
owner-reviewed trigger change; do not rewrite unrelated incumbent workflows.

After editing the declaration, regenerate the index with
`python3 .github/scripts/repo-init-ci.py index --lanes .github/ci-lanes.json --output .github/workflows/README.md`.
The selector checks static caller and gate dependencies with `check-wiring`,
passing the event repository's default branch for trigger coverage;
this check requires Ruby and its standard YAML library on the runner. Add
other workflows to the index separately when needed and preserve their details
outside the marked table. The generator preserves content outside its single
marker pair. An existing unmarked or ambiguously marked index requires an
ownership decision and an explicitly reviewed edit before using the generator;
it is never overwritten automatically.

The selector output describes every declared lane. Each matrix cell writes a
completion record only after its commands pass. The reusable workflow collects
records for the current run attempt and reports one explicit verdict. The gate
validates the selector and lane results from its direct dependencies, including
the exact planned cell list in each successful verdict. Singleton lanes also
report their one verified cell. Older verdict producers must be updated; their
verdicts lack the cell list and fail closed. A partial
rerun that retains prior-attempt evidence requires **Re-run all jobs**.
The example rechecks the checkout after the command and before recording the
cell. These checks detect a changed final HEAD, but do not prove which source
bytes the command used or rule out a temporary revision change.

Run `actionlint .github/workflows/*.yml` in the rendered scratch repository.
Initial setup does not change branch protection or configure required checks.
