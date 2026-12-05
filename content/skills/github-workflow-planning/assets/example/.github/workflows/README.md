# Workflow index

## Workflows

- [`ci.yml`](ci.yml) selects applicable lanes and reports the aggregate CI gate.
- [`reusable-test.yml`](reusable-test.yml) runs the declared test matrix and reports its cell verdict.

## Selectable lanes

<!-- BEGIN repo-init workflow index -->
| Lane | Reusable workflow / caller job | Check | Events | Paths | Cells | Command and cwd | Permissions | Inputs and artifacts | Concurrency | Prerequisites | Gate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| test | .github/workflows/reusable-test.yml / test | test | pull_request, push, workflow_dispatch, merge_group | src/**, tests/**, pyproject.toml, .github/** | linux, windows | python -m unittest discover -s tests / . | contents: read | Expected cells; one evidence artifact per cell and verdict | PR runs cancel superseded runs | Python and project test suite | yes |
<!-- END repo-init workflow index -->
