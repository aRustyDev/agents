# Wasm artifacts QA

The [wasm-artifacts skill](../../skills/wasm-artifacts/SKILL.md) classifies and inventories existing WebAssembly binaries. For an explicit transformation, it produces a replacement with a checked contract and a loader handoff. The entry links directly to the canonical [binary diagnosis guide](../../../wasm-engineering/docs/refs/guides/diagnose.md) and [component guide](../../../wasm-engineering/docs/refs/wasm/component-compose.md).

## Wasm inspection, replacement, and loader handoff

Reproduce on macOS arm64 with Node.js 26.14.0 and wasm-tools 1.264.0 (9929c14cf). From this QA directory, run the fixture into a new child of private scratch.

```sh
WASM_TOOLS=/absolute/path/to/wasm-tools python3 run_artifacts.py "$(mktemp -d)/artifacts"
```

| Check | Exit | Observed |
| --- | ---: | --- |
| Core, replacement and control validation | 0 each | Core modules validate under Wasm 1. The original and replacement export `answer(i32) -> i32` with no imports, private memory of 1–2 pages and an automatic core start function. |
| Component validation and WIT recovery | 0 each | A valid Component Model binary with no top-level imports exports `example:math/arithmetic@0.1.0#double(s32) -> s32`. |
| Truncated core validation | 1, expected | The header identifies the core encoding. Validation stopped in the type section at `0xa`. |
| Explicit rewrite | 0 | `wasm-tools strip --delete '^name$'` removed the optional `name` section. All retained bytes, including the required `contract.fixture` section, matched. |
| Loader on original and replacement | 0 each | The consumer verified the digest and interface, instantiated the bytes, and returned `42` for input `40` through the normal export. |
| Loader on renamed export and wrong digest | 1 each, expected | The valid control exports `other`. The loader rejected the missing `answer`. The original digest was also rejected when presented for the replacement. |

The [versioned inventory](receipts/inventory.json) records the exact section listings, interface details, sources, and digests. The [loader handoff](receipts/handoff.json) refers to that inventory by SHA-256. [Executed commands, status and diagnostics](receipts/commands.json) cover the assembly, validation, transform and consumer calls. The [replacement](fixtures/replacement.wasm) is 102 bytes with SHA-256 `10483e05de963d7507f7eca3b1e34f8b8a00079a1b1733672d26a4df6d2de139`. The [original](fixtures/original.wasm) is 155 bytes with SHA-256 `3383596b131ba8caa7cc4b788e14bf872369adbbbd975e425e6582ddbf2b3fdc`.

The runtime equivalence claim is scoped to the core export, its declared contract, and the exercised input on Node 26.14.0. The component's WIT was inspected statically. The nearby [local workerd replay](receipts/worker.json) ran workerd 1.20261129.1 through an internal service binding and observed a trap on the second shared-instance request. The two fresh-instance requests each returned `1`. The receipt includes artifact hashes, tool commands, compatibility date and flags.

## Published Indexer regression and handoffs

Reused the verified [wasm-reference fixture publication](../wasm-reference/README.md) from [the shared snapshot](../indexer/README.md) at commit `929d4dd61a2fa7e9dd2526b3ef429e779cf20553`. A fresh private copy passed the pinned manifest SHA-256 check and all 50 entries listed in that manifest. The [setup receipt](receipts/indexer-setup.log) lists the copied location, harness hashes and browser versions. [Checksums](receipts/indexer-checksums.log) · [Published revision](https://github.com/aRustyDev/agents/tree/929d4dd61a2fa7e9dd2526b3ef429e779cf20553/tests/wasm/indexer)

| Check | Exit | Receipt |
| --- | ---: | --- |
| `uv run regression.py check "$v1"` with Playwright 1.58.0 and Chromium 145.0.7632.6 | 0 | Both Healthy and Ready edits passed at 1440 px and 420 px. Second builds were byte-identical. [Browser regression](receipts/indexer-regression-chromium.log) |
| `validate_bundle.py "$v1"` | 0 | [Indexer v1 manifest](receipts/indexer-manifest.log) |
| `check_handoffs.py` with all nine fixture paths | 0 | [Architecture handoffs](receipts/indexer-architecture-handoff.log) |
| `check_handoff.py "$plan" "$refactor/index.md"` | 0 | 29 cited tasks, 12 cited gates, and 81 resolved local links. [Planning handoff](receipts/indexer-planning-handoff.log) |

The initial regression exited 2 because the package index was unreachable. An offline retry using cached pinned packages reached Chromium and exited 1 when macOS denied its startup in the parent sandbox. The same offline command succeeded outside that sandbox on the private snapshot. [Initial attempt](receipts/indexer-regression.log) · [Offline attempt](receipts/indexer-regression-offline.log)

## Synthetic two-source format handoff

The [evaluation](format-adapter/evaluation/index.md) lists the actual artifact inventory and loader receipt. The [consumer plan](format-adapter/plan/index.md) links the evaluation finding and the real Indexer service record in separate tasks. The `app-document-search` envelope exercises the v1 format with a synthetic Wasm fixture.

| Check | Exit | Receipt |
| --- | ---: | --- |
| Evaluation manifest and plan manifest | 0 each | [Evaluation](receipts/adapter-evaluation.log) · [Plan](receipts/adapter-plan.log) |
| Two-source planning handoff | 0 | [Scratch handoff](receipts/adapter-handoff.log) · [QA handoff](receipts/adapter-published-handoff.log) |
| Same checker with the finding anchor broken in a fresh copy | 1, expected | [Missing-anchor diagnostic](receipts/adapter-broken-anchor.log) |

Run `python3 make_adapter.py "$v1" /path/to/receipts /unused/scratch/format-adapter` to generate the adapter for a relocated, verified Indexer copy.

## Skill installation and corpus

Skill Creator passed on the candidate and staged entry. All five guide and example links resolved to the workspace's original files. The QMD 2.9.0 scratch index covered 276 Markdown files and retrieved the diagnosis guide. OpenLore's pinned graph resolver found 270 concepts and 69 explicit concept pairs under that same OKF v0.3 root. [Staged validation](receipts/skill-validation.log) · [QMD](receipts/qmd.log) · [Graph](receipts/openlore-graph-stats.json)

The [read-only inputs](receipts/source-inputs.json) have individual SHA-256s. The [before and after fingerprints](receipts/source-integrity.json) cover the installed source, the workspace skill, and its canonical reference corpus. [Corpus maintainer note](corpus-notes.md)

## Fresh Codex discovery

The case manifest holds the verbatim prompts. The fixture recipe records the raw inputs and versions. [Case manifest](case.json) · [Fixture recipe](discovery-fixtures.md)

### Final staged-guide results

Both reruns enabled the installed `wasm-engineering` umbrella and the same eleven staged candidates. The staged set comprised `wasm-artifacts`, `wasm-build`, `wasm-debugging`, `wasm-deploy`, `wasm-design`, `wasm-integration`, `wasm-reference`, `wasm-security`, `wasm-testing`, `wasm-toolchain`, and `wasm-tuning`.

| Case | Thread ID | Chat exit | Verified selection and result |
| --- | --- | ---: | --- |
| Positive | `01a2439d-55dc-71e2-8746-7701eda04100` | 0 | Read staged `wasm-artifacts/SKILL.md` in `item_2` and both canonical guides through its staged links in `item_4`. Classified both binaries and verified that `answer(40)` returned `42` in Node. [Positive trace with wasm-testing](receipts/discovery-positive-with-wasm-testing.json) |
| Nearby | `01a2439d-55db-7051-a8a5-15bc4b467b26` | 0 | Read staged `wasm-debugging/SKILL.md` in `item_2` and the canonical diagnosis guide through its staged link in `item_5`. The second call on the shared instance trapped at `0x38`. Both fresh-instance calls succeeded. [Nearby trace with wasm-testing](receipts/discovery-nearby-with-wasm-testing.json) |

In the nearby run, `item_2` printed the complete staged skill byte for byte. Its trailing `rg` search exited `1` with no matches, as confirmed by an independent replay. The guide read in `item_5` exited `0`. [Nearby command evidence](receipts/discovery-nearby-with-wasm-testing.json)

| Canonical guide | SHA-256 | Verified staged reads |
| --- | --- | --- |
| [`guides/diagnose.md`](../../../wasm-engineering/docs/refs/guides/diagnose.md) | `334a3596f505fd286e1cea88af1eb0ce163c5fede601d3f0fd0b845a8698e2e7` | Positive and nearby |
| [`wasm/component-compose.md`](../../../wasm-engineering/docs/refs/wasm/component-compose.md) | `10f81bfa8ea29ca54820bce9c68cce517e1b355e53fab96aeab1db2b7361109a` | Positive |

### Earlier discovery traces

| Round | Positive | Nearby |
| --- | --- | --- |
| Initial | Opened staged `wasm-artifacts` and both guides. [Trace](receipts/discovery-initial-positive.json) | Opened integration and Workers development, with artifacts as a secondary skill. [Trace](receipts/discovery-initial-nearby.json) |
| Refined description | Opened staged `wasm-artifacts` and both guides again. [Trace](receipts/discovery-refined-positive.json) | Opened artifacts secondarily and found the debugging entry in the workspace as it became available. [Trace](receipts/discovery-refined-nearby.json) |
| Earlier family run | Opened staged `wasm-artifacts` and byte-identical installed copies of both guides. [Trace](receipts/discovery-positive.json) · [Hash comparison](receipts/discovery-guide-hashes.log) | Opened staged `wasm-debugging` and its diagnosis guide. [Trace](receipts/discovery-nearby.json) |
| Staged-guide reruns before wasm-testing | Thread `01a2437d-389a-7bd0-9e51-bcdfff77170f` read staged `wasm-artifacts` and both canonical guides through its staged links. [Trace](receipts/discovery-positive-staged-guides.json) | Thread `01a24385-7ecd-7530-be32-30bd4416f2ee` read staged `wasm-debugging` and the canonical diagnosis guide through its staged link. [Trace](receipts/discovery-nearby-staged-guide.json) |

The app-server inventory records candidate visibility for the earlier family run. [Historical skill inventory](receipts/discoverable-skills.json)

The [guide routing follow-up](guide-routing/README.md) records the positive inventory rerun and both shared guide reads against all 11 current candidates and the installed umbrella.
