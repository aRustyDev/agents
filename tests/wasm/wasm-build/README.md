# Wasm Build QA

The [wasm-build candidate](../../../content/skills/wasm-build/SKILL.md) validated with Skill Creator in the workspace and from a staged path. Both staged projects resolved all nine direct guide and example links. The examples and OKF references resolve to the existing workspace tree. Automatic invocation uses the default enabled policy. [Staged paths and hashes](receipts/staged-links.json)

## Builds and native handoff

| Check | Result |
| --- | --- |
| TinyGo 0.45.0, clean builds A and B | Both Wrangler 4.170.0 dry runs shipped sidecars byte-identical to their respective guests. Raw guest hashes differed in three path-bearing DWARF sections. After removing only DWARF, the bytes match. The typed interfaces and standalone shim also match. |
| TinyGo `-trimpath` variant, clean builds A and B | The original emitted Wasm, JS, matching shim, and source map are byte-identical across both builds. The 358,600-byte Wasm has SHA-256 `98d8694b195df29a1c8c7ce6e0da42ca776b17ee20a107b7d62b885f8dc1b1d0`. The generated dry-run README contains a timestamp and differs. |
| Rust library for TypeScript Worker | Rust and Cargo 1.100.1 ran the fixture's locked build with wasm-bindgen 0.2.130. Wrangler 4.170.0 inlined the generated glue and bundled the byte-identical `arithmetic_bg.wasm` sidecar. The 19,238-byte sidecar has SHA-256 `d879933bbe71d8acc6fd603704d71204e1b6f49a878dca18497c175fb96ac891`. The loader calls `__wbindgen_start`. A second clean build matched eight of nine hashes, including all Wasm, glue, declarations, bundled JavaScript, and the source map. The generated Wrangler README differed only in its timestamp. Replacing that timestamp in scratch copies made all four files in both `dist` directories byte-identical. [Normalized comparison](receipts/rust-repeat-normalized-dist-diff.log) |
| Portable TinyGo handoff | The raw A package passed from a relocated directory. The checker verified the guest digest, its three typed imports, `_initialize()`, and `add(i32, i32) -> i32`. Deleting the standalone glue returned exit 1 before invocation. An independent Node smoke returned `42` and `-3`. |

The [portable package](handoff/README.md) includes the actual raw A input used by the nearby Codex case, the corresponding Wrangler export, and a [versioned receipt](handoff/receipt.json). The [build comparison](receipts/packages.json) records source inputs, all file sizes and digests, and the full build scope. The [command receipt](receipts/checks.json) records exact exits. The standard Go and Rust-authored Worker routes used installed scripts and historical artifacts as read-only references. New execution covered TinyGo and the Rust library shape.

### Rerun the Rust repeatability check

The [check](check_rust_repeatability.py) needs Python 3.11+, Rustup with Rust 1.100.1 and the `wasm32-unknown-unknown` target, Node.js and npm, and the Cargo-locked `wasm-bindgen` 0.2.130 CLI on PATH. Run from the workspace root.

```sh
python3 wasm/qa/wasm-build/check_rust_repeatability.py > rust-repeatability.json
```

The JSON receipt contains raw SHA-256 hashes for every compiler, generated, and Wrangler artifact in both clean builds. The comparison replaces only the `dist/README.md` generation timestamp in memory and checks the full Wrangler output tree. The negative control prepends a line to the generated README in a scratch copy and requires the same comparison to reject it with a README-only difference. The command exits nonzero if a build fails, the normalized directories differ, or the comparison fails to reject the negative control as expected. For offline replay, pass `--offline` with `CARGO_HOME` and `npm_config_cache` pointing to scratch caches that contain the locked dependencies. [Recorded run](receipts/rust-repeatability-check.json)

## Published Indexer regression

Reused the verified `wasm-reference` fixture layout. A fresh archive of publication commit `929d4dd61a2fa7e9dd2526b3ef429e779cf20553` supplied the scratch fixture. The pinned manifest digest passed, and all 50 listed files passed and matched the workspace snapshot. The unmodified regression passed writers, broker settlement, the Healthy and Ready edits, post-edit byte repeatability, and 1440 px and 420 px checks. [Publication and exit statuses](receipts/indexer.json) · [Browser assertions](receipts/indexer-browser-retry.log)

## Indexer architecture handoff

The Indexer manifest and original architecture checker exited 0, covering the v1 and legacy consumers, greenfield requirements, sparse evidence and refactor links. [Manifest](receipts/indexer-manifest.log) · [Architecture checker](receipts/architecture-handoff.log)

## Indexer planning handoff

The original planning checker exited 0 against the published refactor input. It resolved 29 task citations, 12 gate citations and 81 local links. [Planning checker](receipts/planning-handoff.log)

## Synthetic handoff with actual Wasm evidence

The [evaluation](format-adapter/evaluation/index.md) records the actual portable build receipt, and the [plan](format-adapter/plan/index.md) links the finding and a separate Indexer service record. Both validators and the two-input planning checker exited 0 on scratch output. Renaming the finding anchor in a fresh copy returned exit 1 with the missing-anchor diagnostic. The checked-in form links back to the verified workspace fixture. [Handoff](receipts/role-handoff.log) · [Broken anchor](receipts/role-negative.log)

## Fresh Codex discovery

| Case | Observed file reads and result |
| --- | --- |
| Positive | Opened staged `wasm-build` and the TinyGo guide. Built a portable `-trimpath` archive, confirmed the Wasm bytes in Wrangler's multipart dry run, and repeated the archive checks from an extracted workspace. [Trace and output hashes](receipts/discovery-positive.json) |
| Nearby | Opened staged `wasm-integration` and the same TinyGo guide. Reused the actual reactor and glue bytes. Returned `200 / 42` and `200 / 15` via a local workerd service request after the nested sandbox denied the TCP listener. [Trace and output hashes](receipts/discovery-nearby.json) |

The normally installed umbrella and all available staged Wasm siblings competed. The [case manifest](case.json) and [fixture recipe](discovery-fixtures.md) preserve both verbatim prompts, raw inputs, and pass criteria. [Visible candidates](receipts/discoverable-skills.json)

## Full-family Codex discovery

Both projects staged all 11 Wasm family skills, including `wasm-testing`. Codex listed every candidate and the installed `wasm-engineering` umbrella as enabled in each project. [Full-family inventory](receipts/discoverable-skills-full-family.json)

The [runnable discovery check](check_full_family_discovery.py) repeats the two cases and captures confirmed file reads in a JSON receipt. [Run instructions](discovery-fixtures.md#stage-and-run) · [Runnable check receipt](receipts/discovery-full-family-check.json)

- **Positive.** The chat opened `wasm-build/SKILL.md` and the TinyGo Worker guide. Two clean builds produced byte-identical reactors and each Wrangler sidecar matched its compiled guest. [Positive receipt](receipts/discovery-full-family-positive.json)
- **Nearby.** The chat opened `wasm-integration/SKILL.md` and the same guide. It reused the supplied reactor and glue, and local workerd returned HTTP 200 with body `42`. [Nearby receipt](receipts/discovery-full-family-nearby.json)

## Canonical corpus

The original installed skill, workspace umbrella, and 276-file OKF v0.3 root have identical before and after fingerprints. A byte-compared scratch view supplied the same root to OpenLore graph resolution and QMD lexical indexing. The graph resolved 270 concepts and 69 concept pairs, the official OKF validator returned zero errors and warnings, and QMD ranked the TinyGo guide first and retrieved its content. [Fingerprints](receipts/source-integrity.json) · [Graph](receipts/openlore-graph-stats.json) · [OKF](receipts/corpus-okf.log) · [QMD](receipts/qmd-search.json) · [Maintainer notes](corpus-notes.md)
