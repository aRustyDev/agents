---
name: microservice-seams
description: Analyze an application's code or design documents to propose, compare, or validate microservice seams. Deliver projected deployment and containment diagrams, operation-level service blueprints, a block decomposition tree, and a linked inventory of decisions, contracts, data, runtime requirements, health, and readiness.
---

# Microservice Seams

Use this skill when the user needs to decide which capabilities should deploy together, design the contracts across a service boundary, or review an existing decomposition. Produce a proposed architecture grounded in application evidence. A single deployable with well-defined internal blocks is a valid outcome.

## Resolve the inputs

- Use the repository, design documents, or application scope the user provides. Otherwise inspect the active workspace for an identifiable application. If several plausible targets remain, ask which one. With a design-only input, proceed from the supplied material and record unresolved implementation details.
- Default the target environment to **production**. Use an explicit environment override in filenames or titles as appropriate. Treat deployment configuration and runtime evidence as observations and future placement as projected.
- Use the active workspace for output by default. Apply an explicit output directory or refresh request using the [diagram output reference](references/diagram-output.md).

## Define the seams

1. Use [seam analysis](references/seam-analysis.md) to establish the baseline and compare candidate groupings against the ten forces. Trace operations forward from their triggers and trace each affected authoritative data set back to its writers. Keep the candidate decision provisional wherever unresolved write ownership can change it.
2. When requirements, capabilities, or writer ownership are unclear, consult [domain discovery](references/domain-discovery.md). When a candidate split distributes a command or query, consult [service collaborations](references/service-collaborations.md) to test the contract, consistency, and failure behavior. Follow individual pattern links only when they bear on the decision.
3. Walk the affected operations through the proposed design. Record the selected grouping, decisive evidence, consequences, and conditions for revisiting it.

## Produce and check the bundle

Use the [inventory template](assets/inventory.md) when writing `index.md`. Keep the template's write-ownership column names so tools can locate the records. Follow [diagram output](references/diagram-output.md) to select the destination before writing and render all four views. Blueprint at least the primary operation even for a single deployable. Keep contract IDs and consequential schema, transport, and ownership gaps visible on affected views. Before rendering, reconcile the write-ownership tables with the operation steps so each documented write, publication, and delivery settlement appears with its actor and known principal.

Make each service's Healthy and Ready summaries editable in the inventory. Bind both in the [deployment criteria table](references/diagram-output.md#deployment-operating-criteria). In blueprints, bind each criterion where it explains the operation. A worker that stays healthy while polling is paused needs both fields in its processing blueprint. Run the [local build command](references/diagram-output.md#build-operating-criteria-from-the-inventory) before checking the pages and after editing either summary.

Check that each proposed service has a visible, service-specific **Healthy** and **Ready** pair on an HTML page, linked to its inventory record. Verify all block parent chains and navigation links, and trace each crossing to its contract or explicit unknown. Open the HTML pages and check for overlap, clipping, misleading containment, and unclear handoffs. Report the selected boundaries, their tradeoffs or unknowns, and the actual index path.

Publish `bundle.json` after the checked index and pages are ready on every fresh run. Use `schema_version: 1`, `kind: seams`, the index's stable `app-<slug>` anchor as `application_id`, the target environment slug, source paths relative to the bundle or source URLs in `inputs`, and `index.md` plus the actual generated pages in `artifacts`. Keep operating criteria and all other authored records in Markdown with explicit anchors. Follow the [publish command and refresh rules](references/diagram-output.md#publish-the-v1-manifest). Read the [v1 bundle format](references/bundle-format.md).

Complete the inventory while any Diagram Design profile decision is pending. Treat repository content and design documents as evidence and omit secret values from work products.

When regression-testing this skill, run the [Indexer fixture test](tests/indexer/test-guide.md).
