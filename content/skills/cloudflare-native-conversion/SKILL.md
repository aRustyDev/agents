---
name: cloudflare-native-conversion
description: Assess or plan the conversion of an application, service, or tool to Cloudflare Workers. Use for feasibility research, source specifications, phased roadmaps, combining component roadmaps, and publishing GitHub issues and phase-plan links.
---

# Cloudflare-native conversion

Start from the source application's observable behavior and the user's intended workflows. Prefer Workers for the application boundary and Cloudflare bindings for work they can support. Keep the narrowest existing runtime or external dependency that preserves a required behavior when a Workers option cannot yet do so. Describe what runs where and which system owns the data.

## Select the deliverable

- **Assess** when the request expresses interest, asks for research or feasibility, or gives no delivery instruction. Return the scoped verdict, source architecture and representative flows, candidate mappings and tradeoffs, highest-risk unknowns, telemetry findings, and one proposed PoC with pass/fail criteria. Keep the assessment in chat unless asked to save it. Run probes only when requested or already authorized and state the environment and actual results.
- **Prepare** when asked to prepare the conversion roadmap, inventories, or source specification. Save `FEATURES.md`, `CAPABILITIES.md`, and the assessment, conversion map, source spec, and telemetry notes under `docs/`. Use existing findings after checking the source pin and assumptions. Preparation ends with the baseline and proposed phase allocations.
- **Plan** when explicitly asked to deliver the complete roadmap or an implementation plan. Complete or refresh preparation, then write milestone hubs, feature and capability phase plans, the complete documentation book, and issue drafts. A roadmap request that explicitly names the writable GitHub **issue destination** also authorizes publishing or syncing the plan-owned issues and their milestone, type, labels, and native field values there unless the user asks for local drafts only. A named upstream source, checkout remote, or inferred fork alone does not establish an issue destination.
- **Combine** when an application draws on existing component roadmaps. Map each application gate to the component evidence and existing issue that supplies it. Keep each component’s issue markers, milestones and journal. Follow the [composition workflow](references/planning.md#combine-component-roadmaps) and the [MaPi worked example](references/examples.md#mapi-application-roadmap).
- **Push** when explicitly asked to push a conversion roadmap. Use the authorized repository and branch. Prepare the phase-plan URLs, commit and push the roadmap, then sync the plan-owned issues and verify that each issue links to its phase plans on the pushed branch. Use the [push-first publication workflow](references/github.md#push-the-roadmap-before-syncing-phase-links).

Follow explicit scope and output instructions over these defaults. Distinguish the upstream baseline from the implementation destination, and resolve a choice only when it materially changes the verdict or deliverable. For multiple sources, pin and assess each separately before recommending which behavior to carry forward. Use accessible primary documentation or observable contracts for unavailable source and identify what could not be verified.

## Work from evidence

Use [research and mapping](references/research.md) for source discovery, target selection, telemetry, and feasibility. Reuse the installed `cloudflare` skill when available and retrieve current first-party product documentation. Use [examples](references/examples.md) when a difficult boundary is similar to a prior assessment.

Every new GitHub milestone must include a Markdown description that states its objective and exit gate. Prefer a due date when the roadmap supports one. A milestone can be created without a due date.

For saved work, use [planning artifacts](references/planning.md) for the plan directory, inventories, source spec, phase structure, and book. Use [GitHub publication](references/github.md) to draft issues with a Type, labels, Priority, Uncertainty, and Complexity and to publish and verify them with `scripts/publish_issues.py`. Use schema version 2 for new roadmap manifests. In the source specification, link each in-scope compatibility promise to its stable tracked work ID and give its observable acceptance case a stable ID, setup, action and expected result. In the tracking issue’s acceptance criteria, put the case ID, setup, action and expected result together in one visible list item. Preserve literal request and response values, including whitespace inside inline code. Cover acknowledgment and recovery behavior where applicable. Verify pinned citations, check each active inventory allocation against its phase plan in both directions, and follow milestone and phase links to tracked work. Review the outgoing issue bodies in the local preview before publishing. Reuse stable IDs and preserve existing plan and human GitHub edits. Conversion implementation, cutover, and live Cloudflare changes are separate tasks.
