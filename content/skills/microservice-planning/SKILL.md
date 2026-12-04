---
name: microservice-planning
description: Turn microservice architecture, seam decisions, design documents, or PRDs into executable implementation plans. Combine plans into a delivery roadmap with milestones, cross-plan dependencies, and decision or rollout gates.
---

# Microservice Planning

Use the design and seam decisions as inputs. Translate unresolved choices into discovery tasks or decision gates and keep dependent implementation conditional.

- **Plan** from a v1 architecture or seams bundle, a pre-v1 seam index, or raw design, requirements, or PRD documents. Read [Plan](references/plan.md).
- **Roadmap** from one or more v1 plans and any delivery constraints. Read [Roadmap](references/roadmap.md). When asked for both, finish writing and checking the plans before composing the roadmap from them.

## Resolve inputs

Read the [suite bundle format](../../shared/bundle-format.md) in source, or the [staged bundle format](references/bundle-format.md) in a packaged copy. When a manifest is present, validate it and follow its index and relevant source links. For a pre-v1 seam inventory, read its original index and linked records in place. Use actual anchors and keep existing IDs. Where a requirement or decision has no anchor, link its containing section or cite its file and section explicitly. Prefer the inventory's Healthy and Ready criteria for operating requirements. Keep upstream files, display cells, and `seam:` markers intact.

Carry forward the application ID and environment from the inputs when they apply to the whole deliverable. For raw inputs, use a stable `app-<slug>` based on the application. Use `null` for no shared environment scope. For plans from different applications, use the delivery scope the user established. Resolve ambiguity when the inputs give no common application identity.

## Write and verify

1. Prefer `docs/microservices/planning/plan/` or `docs/microservices/planning/roadmap/` under the active workspace for a fresh output. Honor an explicit destination. Run `python3 <skill-dir>/scripts/start_bundle.py <preferred-directory>` to reserve the preferred directory or the first unused numbered sibling if occupied. Form relative links from the returned path.
2. Write `index.md` with explicit anchors and relative links to upstream records. Keep local source paths relative to the bundle. Publish `bundle.json` after all listed files are ready, with `kind` set to `plan` or `roadmap` and no `mode`.
3. Validate v1 inputs and outputs using `python3 <suite-dir>/shared/validate_bundle.py <bundle>` in source or `python3 <skill-dir>/scripts/validate_bundle.py <bundle>` when staged. Resolve local source links to their actual files and anchors or cited sections. For each plan gate, verify that its Sources directly cites the governing upstream requirement or decision. Check task coverage and dependency order against the inputs. Report the actual bundle path and open gates or dependencies that affect delivery.
