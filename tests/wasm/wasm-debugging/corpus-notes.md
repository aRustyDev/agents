# Proposals for the shared OKF corpus

## Distinguish truncated bytes from invalid decoded instructions

In [the binary and import diagnosis guide](../../../content/skills/wasm-engineering/docs/refs/guides/diagnose.md), add a short note that a host's `CompileError` can cover both decoding and validation. The staged truncated fixture has a type section whose payload ends early. wasm-tools 1.264.0 reports an unexpected end of file at `0xa`. Node.js 26.14.0 reports that the type section extends past the module. Use those messages as examples of decoding evidence. Preserve the guide's UUID `0e6afa9f-f3b0-4d43-8718-8ca14361b27b` and existing sources `s1` and `s2`. [New executable evidence](receipts/diagnostic.json)

## Add the single-binary Worker loader comparison

The same guide can cite the local workerd receipt as a narrow example of the Worker path associated with existing source `s5`. With workerd 1.20261129.1, compatibility date `2026-12-01`, and empty explicit flags, the original Worker loader reported a missing callable at `fixture.increment`. The module passed validation and the Node control returned `42`. Renaming the field in the Worker loader recovered the same command and kept the Wasm digest fixed. The earlier [umbrella example](receipts/umbrella-run.json) and its verification remain independently scoped. [Clean replay](receipts/diagnostic-replay.json)

The graph query resolves three backlinks to the diagnosis guide. It also reports `missing_uuid` for the existing navigation page `guides/index.md`. The navigation page is readable and links to the intended guide. This note leaves the corpus metadata and verification history under maintainer ownership. [Graph query](receipts/graph-backlinks.json)
