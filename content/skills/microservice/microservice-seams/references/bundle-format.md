# Microservice bundle format v1

A bundle puts its authored records and navigation in `index.md`. Publish `bundle.json` at the same root after the index and all listed artifacts are ready. The manifest contains discovery metadata. Keep requirements, evidence, scores, decisions, contracts, work items, and operating criteria in Markdown.

```json
{
  "schema_version": 1,
  "kind": "architecture",
  "mode": "refactor",
  "application_id": "app-document-search",
  "environment": "production",
  "inputs": ["../baseline/index.md"],
  "artifacts": ["index.md", "deployment.html"]
}
```

| Field | v1 contract |
| --- | --- |
| `schema_version` | Integer `1` |
| `kind` | `seams`, `architecture`, `evaluation`, `plan`, or `roadmap` |
| `mode` | Required for `architecture`. Choose `current-state`, `refactor`, or `greenfield`. Omit for other kinds. |
| `application_id` | Stable `app-<slug>`. Reuse it across bundles for the same application. |
| `environment` | Environment slug, or `null` when the bundle has no environment scope. |
| `inputs` | Array of source paths relative to the bundle root or source URLs. Use `[]` when there are no sources. A relative input can refer to a sibling or other upstream location. |
| `artifacts` | Array of unique paths to generated files relative to the bundle root. Include `index.md` and every generated page listed by the index. The manifest is implicit. Every path must resolve to an existing file inside the bundle. |

Use lowercase letters and digits in slugs, with hyphens between segments. Use `/` in relative paths. Artifact uniqueness and containment apply to resolved paths, including symlinks and `..` components. Validation checks files named in `artifacts`. Source availability and Markdown link targets are checked during handoff.

## Records and handoffs

Give addressable records explicit HTML anchors such as `<a id="dec-ingestion-indexing"></a>`. Carry forward upstream IDs when the same records appear in a downstream bundle. Use `req-`, `dom-`, `svc-`, `blk-`, `op-`, `int-`, and `dec-` for seam records. Use `finding-` for reviews and `task-`, `mil-`, and `gate-` for planning. The application anchor uses the manifest's `application_id`.

Link to upstream records by path relative to the Markdown file that carries the link, for example `[Ingestion and indexing decision](../design/index.md#dec-ingestion-indexing)`. For raw inputs without record IDs, cite the source path and section. Check that local handoff links reach the intended files and anchors.

## Validation and legacy seam indexes

Run `python3 microservices/shared/validate_bundle.py <bundle-directory-or-index.md>` from the suite workspace. In a staged skill use `python3 <skill-directory>/scripts/validate_bundle.py <bundle-directory-or-index.md>`. The validator uses the Python 3.10+ standard library and exits nonzero with the invalid field or path on failure.

A pre-v1 seam bundle has a generated seam `index.md` and no manifest. Consumers can use `is_legacy_seam_index(path)` from the validator to recognize this case and read the index and linked pages directly. Preserve those paths and IDs. If a manifest is present, validate it as v1. Healthy and Ready remain editable display cells in the seam inventory. The existing `seam:` markers declare the HTML views rebuilt from those cells.
