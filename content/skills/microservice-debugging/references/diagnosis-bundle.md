# Diagnosis bundle

Use the [bundle format guide](bundle-format.md). Validate manifest-bearing inputs before using their records. A pre-v1 seam index can be read in place with its original paths, IDs, and linked pages. Follow its Markdown inventory for operating criteria and ownership. For raw design or raw incident evidence, cite the file and relevant section, lines, query, or time window. Retain upstream IDs for any records carried forward.

## Write the index

Reserve the preferred location before writing so all links are relative to the actual output. Run `python3 <skill-dir>/scripts/start_bundle.py <preferred-directory>`. The default preferred directory in the active workspace is `docs/microservices/debugging/diagnose`. Use the location printed by the helper. An occupied `diagnose` yields `diagnose-2` or the next available number.

Title `index.md` as a diagnosis and include the application anchor. Start with the reported symptom, affected operation, environment, impact, time window, and a concise conclusion with its confidence. Link the expected path and evidence sources. Include a short timeline and the material hypotheses, with discriminators for any that remain open.

Use an explicit HTML anchor such as `<a id="finding-indexer-admission"></a>` at each reusable finding. Give each finding enough context for an engineer following a direct link to act on it.

- **Evidence** — Compare the expected behavior with the actual boundary behavior. Link the upstream service, operation and interaction records that apply, and the runtime or synthetic evidence with its correlation and provenance.
- **Conclusion** — State the evidenced departure, cause or leading explanation, confidence as **Confirmed** or **Provisional**, and any remaining uncertainty. Name the scope of confirmation.
- **Verification** — Give the setup, trigger or query, and observable acceptance evidence. Include pass and fail conditions and whether the check ran. For a provisional cause, give the discriminator before asking for a fix.
- **Follow-up** — Describe the scoped change, test, instrumentation, or rollout work and link any existing work item. Name the owner only when established.

## Publish and verify

After the index and any other generated artifacts are ready, publish `bundle.json` with the following fields.

| Field | Value |
| --- | --- |
| `schema_version` | Integer `1` |
| `kind` | `evaluation`. Omit `mode`. |
| `application_id` | The upstream stable `app-<slug>` or a stable slug derived from the application in raw inputs |
| `environment` | The affected environment slug when established, or `null` for a diagnosis with no environment scope |
| `inputs` | Source URLs or paths relative to the diagnosis root. List the upstream indexes and incident evidence used. An empty list is valid without source files or URLs. |
| `artifacts` | Unique relative paths to generated files including `index.md`. Each must resolve to an existing file inside this bundle. The manifest is implicit. |

Run `python3 <skill-dir>/scripts/validate_bundle.py <bundle>`. If the shared files are unavailable, check the field rules above directly, including lowercase slug syntax and containment and uniqueness of resolved artifact paths. Apply the same field checks to upstream seam and architecture manifests. For a seam bundle use `kind: seams` with no mode. For architecture use `kind: architecture` and a mode of `current-state`, `refactor`, or `greenfield`. Resolve local source and finding links to their actual files and explicit record anchors or cited sections. Keep the timeline, evidence, and operating criteria in Markdown.
