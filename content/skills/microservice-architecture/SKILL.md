---
name: microservice-architecture
description: Document a microservice application's current architecture, evaluate a supplied design, refactor a baseline under target constraints, or design a greenfield system from requirements. Accepts repositories, deployment evidence, design documents, and seam inventories. Use microservice-seams for detailed decomposition and comparison of service boundaries.
---

# Microservice Architecture

Choose the mode from the requested outcome. Ask only if the mode or a missing input would materially change the deliverable.

| Mode | Start with | Deliver |
| --- | --- | --- |
| `current-state` | Repository, deployment evidence, design documentation, or seam inventory | An architecture that records evidenced responsibilities, ownership, contracts, deployment, failure paths, and unresolved claims |
| `evaluate` | The design to assess, including a seam inventory when supplied as the design | An evaluation with evidence-linked findings, severity, scores, coverage, and recommended revisions |
| `refactor` | A baseline design and target constraints | A revised architecture with linked baseline records, the reasons for changes, and carried-forward IDs and open issues |
| `greenfield` | Requirements and constraints | A proposed architecture with responsibilities, state ownership, contracts, operating expectations, deployment boundaries, and explicit assumptions |

## Work from the evidence

1. Identify the application, environment scope, source revisions when available, and affected operations. Read a supplied seam inventory and follow its relevant records. Preserve the distinction between claims in a design and observations of implementation or runtime. Raw documents and repository evidence work directly without a decomposition run.
2. Trace the primary operations from trigger to visible outcome, including authoritative writes, cross-boundary contracts, failure, and recovery. Capture where knowledge ends and what evidence would close a consequential gap. Call `microservice-seams` when detailed boundary comparison is in scope and the skill is available. Use the supplied boundaries or clearly labeled hypotheses to continue the architecture workflow from available evidence.
3. Use [mode-specific writing guidance](references/modes.md) for the selected output. Keep **Healthy** as progress or liveness and **Ready** as admission to work, with dependency loss and recovery when relevant. Platform selection and diagrams are optional. If rendering diagrams, distinguish observed and proposed placements and link material nodes and crossings to inventory records.

## Publish the bundle

Use [artifact format v1](references/bundle-format.md) for the index, manifest, evidence links, and legacy compatibility. Put architecture content in `index.md` and use explicit anchors for reusable records. Link back to specific upstream records and retain upstream IDs when carrying them forward. Keep input bundles available as referenced baselines.

Default to `docs/microservices/architecture/<mode>/` in the active workspace, including `evaluate` for evaluations. Honor an explicit destination. If occupied, choose the first unused numbered sibling (`-2`, `-3`, and so on) before writing and use that destination for all relative links.

Check generated paths, local evidence links and fragments, and application identity against the inputs. Write `bundle.json` after the listed files are ready. Run `python3 <skill-dir>/scripts/validate_bundle.py <bundle>`. Report the actual bundle path and consequential evidence gaps.
