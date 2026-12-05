---
type: Tool Guide
title: WASM Engineering verification tools
description: Use the maintenance and example tools to refresh evidence and make verification reproducible.
tags:
- wasm
- tools
- reproducibility
- okf
- qmd
- testing
status: stable
x-wasm-stage: distilled
sources:
- resource: https://agentskills.io/specification
  id: skills
  x-wasm-source-id: src-f36ae4007ec3a8cf
- resource: https://github.com/open-knowledge-format/open-knowledge-format/blob/527e81aff55992be21507e97004286789126f88c/SPEC.md
  id: okf
  x-wasm-source-id: src-950c1e9a4a5b3fae
- resource: https://openlore.sh/docs/docsets/
  id: lore
  x-wasm-source-id: src-6048b69ee4140b5e
- resource: https://github.com/tobi/qmd
  id: qmd
  x-wasm-source-id: src-79f49fc219e62c15
- resource: https://developers.cloudflare.com/workers/local-development/
  id: workers
  x-wasm-source-id: src-27105f7f55548960
x-wasm-id: b9e15716-8d05-46ef-8a0a-76fd220add31
id: b9e15716-8d05-46ef-8a0a-76fd220add31
generated:
  by: codex/wasm-engineering
  at: '2026-12-03T15:50:19+00:00'
x-wasm-review-state: approved
x-wasm-needs: []
x-wasm-word-count: 418
x-wasm-outbound-links:
- https://agentskills.io/specification
- https://github.com/open-knowledge-format/open-knowledge-format/blob/527e81aff55992be21507e97004286789126f88c/SPEC.md
- https://openlore.sh/docs/docsets/
- https://github.com/tobi/qmd
- https://developers.cloudflare.com/workers/local-development/
verified:
- by: process:wasm-maintainer-tool-verification
  at: '2026-12-03T14:26:09+00:00'
---

# WASM Engineering verification tools

Run the commands from the agents checkout. The corpus is ordinary Markdown with linked reference pages. OKF validation, graph analysis, local serving, QMD retrieval, and runnable Worker examples answer different verification questions. [^skills] [^okf] [^lore] [^qmd] [^workers]

| Tool | Interface and requirements | Acceptance and failure |
| --- | --- | --- |
| Source inventory and refresh | Python and curl. `python3 packages/tools/wasm/sources.py refresh .cache/source-candidate.json` reads the reviewed input URLs and writes one record per attempt. `review` takes the candidate and output paths and compares against the baseline by stable source ID. | A failed fetch still produces a row. Review reports new, removed, changed, and unchanged records. Refresh rejects the baseline path as its output. |
| Capture and corpus checks | Locked Python dependencies, pinned OKF validator, and the sibling lore_okf checkout. `just --justfile packages/tools/wasm/justfile check SKILL` validates, then produces sorted graph, vocabulary, and skill audit JSON. `just --justfile packages/tools/wasm/justfile backlinks SKILL` regenerates occurrence metadata and the file-line report. | Missing inputs, invalid metadata, unresolved canonical links, and a failed navigation threshold fail the check. An intentionally unresolved pilot link is recorded in the pilot report. |
| OpenLore and QMD evidence | Local OpenLore and SSH test identity for `just --justfile packages/tools/wasm/justfile serving SKILL`. QMD and the pinned GGUF file for `just --justfile packages/tools/wasm/justfile retrieval SKILL MODEL`. Disposable config, keys, and indexes are generated when the tools run. | Serving compares document content and asserts denial outside the grant. Retrieval records lexical and vector rank and confirms full-document reads. Missing model or unexpected data fails with a scoped diagnostic. |
| Worker checks | `python3 packages/tools/wasm/examples.py workers .cache/receipts` builds each fixture and issues local HTTP requests. See each example README for pinned toolchains and npm dependencies. | Any non-200 status, incorrect body, build failure, or startup timeout produces a failed receipt and a nonzero exit. The runner terminates local processes. |
| Secondary host checks | `just skill::secondary-hosts` exercises the local Chromium, Bun, Wasmtime, and Node fixtures. Set `BROWSER_BIN` and install the tools in the [example](../../../../assets/examples/secondary-hosts/README.md). | Any failed lane exits nonzero, prints its diagnostic, and skips its success receipt. Use an empty output directory for a new review. |
| Binary diagnosis and measurement | `just skill::diagnose` uses Node.js and wasm-tools for valid, invalid, and mismatched binaries. `just skill::benchmark` uses Node.js, Wrangler, wasm-tools, and Binaryen for a fixed CPU workload. | Receipts record versions and assertions. Diagnostic failures include the observed error. The benchmark checks all response bodies before reporting sizes and timings. |

The source manifest records the original URL, category, stable source ID, final and canonical URLs, retrieval time and status, known revision, archive or duplicate relations, SHA-256, and reuse evidence. Captured OKF pages point to it by source ID. Reviewed source changes enter the canonical tree only after a maintainer assesses content drift and reuse. The graph uses source-located explicit links, while QMD neighborhood scores inform review suggestions. [^okf] [^qmd]

```mermaid
flowchart LR
  I[Seed inventory] --> C[Candidate manifest]
  C --> R[Source review]
  R --> K[Canonical OKF corpus]
  K --> G[Graph and navigation checks]
  K --> S[OpenLore and QMD]
  K --> W[Skill and runnable examples]
```

[^skills]: [Agent Skills specification](https://agentskills.io/specification)
[^okf]: [OKF v0.3 specification](https://github.com/open-knowledge-format/open-knowledge-format/blob/527e81aff55992be21507e97004286789126f88c/SPEC.md)
[^lore]: [OpenLore docsets](https://openlore.sh/docs/docsets/)
[^qmd]: [QMD](https://github.com/tobi/qmd)
[^workers]: [Workers local development](https://developers.cloudflare.com/workers/local-development/)
