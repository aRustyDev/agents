# Wasm debugging QA

The [wasm-debugging candidate](../../../content/skills/wasm-debugging/SKILL.md) routes to the canonical [binary and import diagnosis guide](../../../content/skills/wasm-engineering/docs/refs/guides/diagnose.md). Skill Creator's quick validator exited 0 on the candidate and both staged paths. Both staged installs resolved all four guide and example links to the shared workspace tree. The canonical OKF v0.3 root served the fresh OpenLore graph query and QMD index. Graph stats and backlinks exited 0. QMD indexed 276 Markdown files and retrieved the guide with its original UUID. This run exercised QMD indexing and document retrieval. [Validator](receipts/skill-validator.log) · [Staged paths](receipts/staged-inputs.json) · [Corpus consumers](receipts/corpus-consumers.log)

## Wasm diagnosis

All new executions ran locally on macOS 27.3 arm64 with wasm-tools 1.264.0 and Node.js 26.14.0. The Worker used workerd 1.20261129.1, compatibility date `2026-12-01`, and empty explicit flags. The 90-byte handwritten WAT guest is wasm32 core with SHA-256 `ea8c2b5365545435cce1001f182df11939ced3bb70512c8397361ba31ecc6549`. The artifact receipt includes compiler, runtime, format, loader digests, exact argv, and captured streams.

| Check | Command | Exit and observation |
| --- | --- | --- |
| Shared example | `WASM_TOOLS=<wasm-tools> node diagnose/run.mjs` in a scratch copy | 0. Core, WASI Preview 1 and truncated-binary assertions passed. [Output](receipts/umbrella-run.json) |
| Truncated type section | `wasm-tools validate truncated.wasm` and `node harness.mjs truncated.wasm` | 1 and 1. Unexpected EOF at `0xa` in wasm-tools. Node threw a raw `CompileError` before instance construction. [Diagnostic](receipts/diagnostic.json) |
| Valid binary | `wasm-tools validate unit.wasm`, `wasm-tools print unit.wasm`, and Node's `WebAssembly.Module.imports` | 0 for all three. The binary requires the function `fixture.increment(i32) -> i32`. |
| Original Worker entry | `workerd test worker.capnp` | 1. `LinkError` for import #0, `fixture.increment`, which requires a callable. The loader supplied `fixture.next`. |
| Repair and rerun | `patch -p0 -i <worker-import.patch>` and `workerd test worker.capnp` | 0 and 0. One field changed and the Worker returned `42` with the same guest digest. [Patch](receipts/worker-import.patch) |
| Matched control | `node harness.mjs` | 0, output `42` with the same guest. |

If an instrumented failing invocation still reports the same LinkError with a callable at `fixture.increment` on the exact import object passed to the engine, the field mismatch fails to explain that observation. Inspect the loader and binary actually used by that invocation.

## Wasm handoff

The clean downstream replay consumed the [v1 diagnosis](receipts/diagnostic.json) and [exact repair](receipts/worker-import.patch). It rebuilt the guest, checked the WAT, Wasm, and loader digests, reproduced the original Worker exit 1 and raw exception, applied the fix, and reproduced Worker and Node exit 0 with `42`. The replay command exited 0. [Clean replay](receipts/diagnostic-replay.json)

```sh
qa="$PWD/wasm/qa/wasm-debugging"
scratch="$(mktemp -d)"
python3 "$qa/check-wasm.py" "$scratch/diagnosis" > "$scratch/diagnostic.json"
python3 "$qa/check-wasm.py" "$scratch/replay" --replay \
  "$scratch/diagnostic.json" "$scratch/diagnosis/worker-import.patch"
```

## Indexer regression

Reused the existing wasm-reference fixture publication in [wasm/qa/indexer](../indexer/README.md). A local publication checkout supplied the commit-pinned manifest comparison and archive extraction. The manifest pin and all 50 listed files passed checksum verification at commit `929d4dd61a2fa7e9dd2526b3ef429e779cf20553`. The run used a private snapshot copy with all nine paths from `fixtures.json`. [Publication and checksums](receipts/indexer/publication.json) · [Pinned manifest](receipts/indexer/manifest-pin.log) · [File hashes](receipts/indexer/snapshot-files.log)

`uv run regression.py check "$v1"` passed with Playwright 1.58.0's Chromium headless shell 145.0.7632.6 and uv 0.13.12. Healthy and Ready edits were tested independently with byte-identical second builds. Chromium passed at 1440 px and 420 px. Writer and broker settlement assertions also passed. The first Chromium run exited 1 because macOS denied Mach port registration. The unchanged command exited 0 with the required host access. The separate manifest validator exited 0. [Commands and statuses](receipts/indexer/checks.json) · [Regression output](receipts/indexer/indexer-regression.log) · [First attempt](receipts/indexer/indexer-regression-macos-denied.log)

To rerun, use `python3 "$qa/check-indexer.py" "$(mktemp -d)"` with Playwright's matching browser available under `PLAYWRIGHT_BROWSERS_PATH`. The script stages the original harness, verifies both checksums before running it, and records each command and exit status.

## Indexer architecture and planning handoffs

The original architecture checker exited 0 across the v1, legacy, evidence-limited and greenfield lanes. The original planning checker consumed the refactor and exited 0, resolving 81 links, 29 task citations, and 12 gate citations. [Architecture handoff](receipts/indexer/architecture-handoff.log) · [Planning handoff](receipts/indexer/planning-handoff.log)

## Synthetic evaluation-to-plan handoff

The [evaluation](format-adapter/evaluation/index.md) includes the actual debugging receipt in its artifact manifest and anchors the import finding. The [plan](format-adapter/plan/index.md) consumes that finding and separately links the real `svc-indexer` record. Both manifests use `app-document-search` as a test envelope. The Worker shown in the receipt is a synthetic fixture.

The evaluation validator, plan validator, and two-source planning checker all exited 0 in scratch. A separate relocated copy changed the finding anchor. The same planning checker then rejected the broken target and exited 1, as expected. The QA copies also passed the original validators and handoff checker. [Build the adapter](make-adapter.py) · [Successful handoff](receipts/adapter/handoff.log) · [Broken-anchor diagnostic](receipts/adapter/broken-anchor.log)

## Codex discovery

Two fresh chats ran the verbatim [prompts](case.json) using GPT-6.2 Sol. Both exited 0. The installed umbrella and the nine available candidates were enabled. The [fixture recipe](discovery-fixtures.md) records the sources, tool versions, and independent observable assertions.

| Check | Observed skill and result |
| --- | --- |
| LinkError diagnosis | Opened staged `wasm-debugging/SKILL.md` and `guides/diagnose.md`, reproduced the failure, repaired the loader, and confirmed the unchanged guest returned `42`. [Positive trace](receipts/discovery-positive.json) |
| Binary inventory | Opened staged `wasm-artifacts/SKILL.md` and the component guide. Inspected both binaries and identified the component's WIT export. [Nearby trace](receipts/discovery-nearby.json) |

## Full-family discovery rerun

Both fresh chats ran with all eleven candidate copies and the installed `wasm-engineering` umbrella enabled. The fixture hashes matched the earlier tests. A sibling entry changed during the first attempt against live workspace links, so the recorded rerun used fixed copies of the candidates with links to the same canonical guides. All staged entry hashes and the umbrella entry hash matched before and after the rerun. [Enabled inventory](receipts/full-family/discoverable-skills.json) · [Fingerprints](receipts/full-family/skill-fingerprints.json) · [First attempt](receipts/full-family/first-attempt.json)

- The LinkError prompt opened `wasm-debugging/SKILL.md` and `guides/diagnose.md`. The Worker and Node control returned `42` after the one-field loader repair, and the guest digest stayed fixed. [Tool trace](receipts/full-family/discovery-positive.json)
- The inventory prompt opened `wasm-artifacts/SKILL.md`, `guides/diagnose.md`, and `wasm/component-compose.md`. The binary inventory identified `sample-b.wasm` as the component and extracted its WIT export. [Tool trace](receipts/full-family/discovery-nearby.json)

## Source integrity and evidence limits

The installed extraction source, workspace umbrella entry, and canonical corpus hashes matched before and after. The source's hosted traces and release-recovery receipts are historical. This session exercised local decoding, linking and recovery plus core and component inventory. New hosted telemetry, guest profiling, and component execution remain outside the recorded evidence. [Source integrity](receipts/source-integrity.json) · [Corpus maintainer proposals](corpus-notes.md)
