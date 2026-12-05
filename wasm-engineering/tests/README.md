# Skill workflow review

Start with the [10-workflow taxonomy](flows/TAXONOMY.md), then open the page for the user task. The [criteria](CRITERIA.md) define how to audit a route, exercise its example, and score the assets that support it. The [latest installed assessment](reviews/2026-12-03/mixed-rollout-rescore.md) includes the workflow, host and artifact matrices, the mixed-version D1 rollout, the isolated compatibility flag comparison, and prioritized gaps. The [results lock](.results.lock.json) preserves each review and its evidence hashes.

The [December 3 local review](reviews/2026-12-03/REVIEW.md) scores the installed and workspace copies separately. Its host and artifact matrices link the prompt controls, eight-criterion scores and runtime receipts. The lock preserves the baseline under `flows` and the dated observations under `review_runs`.

After installation, the [fresh Codex selection check](reviews/2026-12-03/fresh-codex-selection.md) replayed the same 20 prompts. The lock records the selected skill, primary document, exact-match verdict and thread for each under `codex_selection_runs`.

The [D1 routing regression check](reviews/2026-12-03/d1-routing-selection.md) compares those observations with the replay after updating the skill description and the restart and rollback guidance.

## Run a review

1. From the skill root, record the revision, host, artifact, scope, and tooling versions for the case. Use the pinned dependencies in its example README.
2. Give a fresh agent the flow's semantic prompt and only the project context a user would provide. Start the manual route check from [SKILL.md](../SKILL.md). Record selection, opening link paths, selected commands, and the next observable result. Run nearby controls separately.
3. Use the flow's acceptance steps in a disposable local environment. Check the observable result against the expected value or diagnostic. A hosted case needs a separately authorized environment and its own evidence.
4. Assess the criteria against the observed route and save any new receipts. Update the flow's assessment and the corresponding lock entries together. Record a blocker or conflicting result even when an earlier receipt exists.

```sh
just --list --list-submodules
just skill::check '/absolute/path/to/skill-creator/scripts/quick_validate.py'
uv run --locked python -m unittest discover -s tests -v
```

Runtime acceptance is opt-in by flow. The ordinary unit suite checks the review files and evidence lock without launching runtimes, making HTTP requests, or installing dependencies. [Skill verification report](../reports/README.md)
