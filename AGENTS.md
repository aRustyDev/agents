# Agent instructions

This repository maintains reusable agent context, published skills and plugins, and the tools that manage them. The [repository README](README.md) maps the workspace. Follow the nearest applicable `AGENTS.md` for scoped maintenance instructions.

## Working in this repository

- Follow the [content authoring guide](content/AGENTS.md) when editing reusable components. Edit source files under their documented directories. The local Claude Code links are created by `just setup-claude-project` and point back to those sources.
- Put work-specific specs and plans in [.agents/plans/](.agents/plans/). Use the [plan schema](docs/src/context/plan/schema.md) for multiphase plans. Store findings and evidence with the plan or in [.agents/research/](.agents/research/) as appropriate.
- Preserve recorded verification evidence and vendored material when updating live paths or conventions. Change the source of a generated artifact and use its documented maintainer workflow to regenerate it.
- Use the root `justfile` for common repository commands. Give public recipes short descriptions and use script recipes for multi-step shell logic.
- Keep agent instructions current and specific to the repository. Include the applicable conventions, constraints, and checks. Link to the rationale for significant decisions.

## Checks

Run the checks relevant to the change from the repository root.

| Change | Check |
| --- | --- |
| CLI or shared TypeScript tooling | `bun test packages/cli packages/core packages/kg packages/sdk` |
| Claude plugin manifests | `just agents plugin validate-all` and `just agents plugin validate-marketplace` |
| Root task recipes | `just --list` and `just --fmt --check --unstable` |
| Pre-commit configuration | `pre-commit validate-config` |
| Docs and path moves | `git diff --check` and verify the changed links and consumers |

## Issue tracking and handoff

Use beads for all issue tracking. Pass `--json` for programmatic calls. Run `bd onboard` for setup and `bd prime` for current workflow guidance. Use `bd ready --json` to find unblocked work, `bd show <id>` for context, and `bd update <id> --claim --json` when starting. Track follow-ups with `bd create` and link discoveries to their parent issue with `discovered-from`. Use `bd close <id> --reason "Completed" --json` when work is complete. Plans hold the design and acceptance criteria. Beads holds task status and dependencies.

Before handing off, finish the relevant quality gates, update the issue records, and commit the intended changes. Update the branch with `git pull --rebase`, sync issues with `bd dolt push`, push the branch, and verify with `git status` that it is up to date with its upstream. Clean up temporary stashes or branches created for the work and report the verification results and open follow-ups.
