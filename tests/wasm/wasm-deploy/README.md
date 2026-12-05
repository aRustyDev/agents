# Wasm Deploy QA

The [candidate](../../../content/skills/wasm-deploy/SKILL.md) opens the shared [release guide](../../../content/skills/wasm-engineering/docs/refs/cloudflare/release-and-observe.md), OKF UUID `34f59b53-c97a-4d1d-b768-80f81f63c3f7`. Its relative example link leads to the [two-build rehearsal](../../../content/skills/wasm-engineering/examples/worker-release/README.md). The [fixture recipe](discovery-fixtures.md) gives the source locations, preparation commands, and expected observations. Command logs include the executed arguments, diagnoses, and exit codes.

## Local Wasm release and operator handoff

On macOS 27.3 arm64, Node 26.14.0 and Wrangler 4.170.0 ran workerd 1.20261129.1 at compatibility date `2026-12-01` with an empty flag list. The distinct core Wasm v1 guests target `wasm32-unknown-unknown`. Their build receipt identifies Rust 1.100.1, wasm-bindgen 0.2.130, and worker-build 0.9.0. This session verified and ran the prepared bytes. The stock build setup found older worker-build and wasm-bindgen binaries, the sandbox blocked rustup's target check, and the empty offline npm cache could not supply the lockfile dependencies. The fresh rehearsal used a scratch copy of the existing pinned Wrangler dependency tree. [Setup diagnostic](receipts/local-setup.log) · [Release inputs and hashes](receipts/rollback-handoff.json)

| Check | Exit | Observation |
| --- | ---: | --- |
| `python3 rehearse.py "$umbrella" "$packages" "$trial" rehearse` | 0 | A served the baseline workload and wrote a baseline row. B read it after the additive migration, returned a correlated synthetic guest error, and wrote a new row on the same `DB` and local state. [Command](receipts/local-rehearse.log) · [Handoff](receipts/rollback-handoff.json) · [Candidate log](receipts/candidate.log) |
| Renamed-column control in the same command | 0 | Preflight rejected the incompatible schema in disposable D1 and the control row survived undoing the rename. [Schema control](receipts/schema-control.json) |
| `python3 rehearse.py "$umbrella" "$packages" "$trial" operator` | 0 | A separate consumer verified A's guest and JS digests, config, and D1 binding from the handoff. It restored A, observed HTTP 200, and read B's new value through A. An independent D1 query confirmed B as writer and both migrations still applied. [Command](receipts/local-operator.log) · [Operator receipt](receipts/operator.json) |
| `python3 tools/mixed_rollout.py verify reports/worker-p0/hosted-mixed-rollout.json` | 0 | Offline verification of historical hosted split traffic, both writers, all four reader combinations, final D1 rows, and the one-flag comparison. [Historical replay](receipts/hosted-replay.log) |

A's Wasm SHA-256 is `37707bee6d5dbae53efab08aad56bdb2e6c29fdfde0657b2efa13d42a628be28`. B's is `a943b034211d66bcb6bf849c6ce00f03652866dcd00a1707f6806415ba8b1e14`. The operator read `written-64d28f7eb00a45928446` from A with D1 writer `B`. The handoff holds the full source and upload-payload hashes, binding mapping, compatibility settings, incident request ID, and raw probe logs. Live hosted traffic, hosted D1 recovery, and fresh compilation are outside this session's observed results.

## Indexer regression and handoffs

Reused [the verified wasm-reference fixture snapshot](../indexer/README.md) in a private copy. The downloaded [publication](https://github.com/aRustyDev/agents/tree/929d4dd61a2fa7e9dd2526b3ef429e779cf20553/tests/wasm/indexer) at commit `929d4dd61a2fa7e9dd2526b3ef429e779cf20553` matched the workspace copy. Both manifests matched pinned SHA-256 `5bc39a69f6adaedc9749f9d6db9f7554a60fad4b7eae081017ef5a73030036a9`. All 50 file checksums passed in both trees. The original download attempt exited 6 on DNS and the authorized network retry, extraction, and verification exited 0. [Provenance receipt](receipts/indexer-provenance.log)

| Command | Exit | Observation |
| --- | ---: | --- |
| `python3 stage_skill.py microservice-seams "$stage"` | 0 | Staged the existing test harness. [Staging](receipts/indexer-final-stage.log) |
| `uv run regression.py check "$v1"` | 0 | Pinned Playwright 1.58.0 ran the existing assertions at 1440 px and 420 px. Healthy and Ready were edited independently, and each second build was byte-identical. [Regression](receipts/indexer-final-regression.log) |
| `python3 validate_bundle.py "$v1"` | 0 | Native v1 manifest and artifacts resolved. [Manifest](receipts/indexer-final-manifest.log) |
| `python3 check_handoffs.py --seams "$v1" --legacy "$legacy" --evaluate "$evaluate" --refactor "$refactor" --current-state "$current" --greenfield "$greenfield" --requirements "$requirements" --sparse-evaluate "$sparse" --plan "$plan"` | 0 | Native architecture scenarios and refactor-to-plan links passed. [Architecture](receipts/indexer-final-architecture.log) |
| `python3 check_handoff.py "$plan" "$refactor/index.md"` | 0 | The Indexer's real refactor-to-plan handoff passed, including 81 local links. [Planning](receipts/indexer-final-planning.log) |
| `python3 validate_bundle.py "$role_evaluation"` and `python3 validate_bundle.py "$role_plan"` | 0 each | The [evaluation](format-adapter/evaluation/index.md) lists and cites the actual discovery and operator receipts. The [plan](format-adapter/plan/index.md) cites the evaluation and Indexer inputs. [Evaluation validation](receipts/adapter-evaluation.log) · [Plan validation](receipts/adapter-plan.log) |
| `python3 check_handoff.py "$role_plan" "$role_evaluation/index.md" "$v1/index.md"` | 0 | The synthetic rollback task resolved its finding and the separate Indexer task resolved the real `svc-indexer` record. Both bundles use `app-document-search` for the format test. [Two-source handoff](receipts/adapter-handoff.log) |
| The same command in a fresh copy with the finding anchor renamed | 1, expected | Rejected the exact missing finding anchor. [Negative control](receipts/adapter-negative.log) |

## Actual Codex selection

Both fresh ephemeral chats used Codex CLI 0.173.0 and GPT-6.2 Sol with the available sibling candidates, the user-installed umbrella, and the general Workers release skill enabled. [Exact prompts](case.json) · [App-server inventory](receipts/discoverable-skills.json)

| Case | Thread | Exit | Observed open and result |
| --- | --- | ---: | --- |
| Positive | `01a2437c-4843-7d10-ae7a-8bfd16968c38` | 0 | Opened staged `wasm-deploy/SKILL.md` and the release guide. A, B, and restored A used different processes and the same state. A served B's `rollback-b-dd203981c8ce` row and direct D1 readback confirmed writer B. [Selection trace](receipts/discovery-positive.json) · [Actual output](receipts/discovery-positive-runtime.json) |
| Nearby | `01a2437c-4845-7a83-97a4-9b4800ac4d6e` | 0 | Opened staged `wasm-integration/SKILL.md` and the D1 guide. The chat wired the local binding, observed HTTP 200 on write and read across process restart, and verified the same Wasm and JS digests. A first probe fell outside its own expected-status assertion despite HTTP 200, then a successful restart read confirmed the exact value. [Selection and execution trace](receipts/discovery-nearby.json) |

The [full-family discovery matrix](../family-discovery/README.md) includes both cases against all eleven frozen candidates.

### D1 routing rerun

The [integration skill](../../../content/skills/wasm-integration/SKILL.md) now covers the fixed-binary D1 workflow from local binding setup through the restart check. Both verbatim deploy prompts ran in fresh chats with all eleven candidates and the installed `wasm-engineering` umbrella enabled. Both exited 0. [Entry reads, inventories, and runtime evidence](receipts/d1-routing-rerun.json)

- The nearby chat opened only `wasm-integration` and read its D1 guide. A new local process returned HTTP 200 for the retained record. The Wasm and JS hashes matched their input hashes.
- The rollback chat opened only `wasm-deploy` and read its release guide. Restored A returned HTTP 200 for B's row, and a direct D1 query confirmed B as the writer.
- The nested chat could not signal an abandoned readiness probe. The outer runner stopped that probe, and all test listeners were closed.

## Shared corpus and source integrity

- Skill Creator's `quick_validate.py` exited 0 on the actual candidate and staged location. The four direct links resolved from the staged skill to their canonical guide or example. Both candidate symlinks are relative. [Validation](receipts/skill-validation.log)
- The pinned OKF v0.3 validator exited 0 on the byte-equivalent disposable view. It checked 276 files with 0 errors, 0 warnings, and 274 informational messages. The same view supplied both graph resolution and QMD. [OKF validation](receipts/okf-validator.log)
- OpenLore graph backlinks resolved both guides and the stats found one `/docs/refs` bundle with 270 concepts. The initial interpreter lacked DuckDB, and the locked environment passed on retry. QMD 2.9.0 indexed 276 documents, found the release guide in lexical search, and retrieved it. [Graph retry](receipts/openlore-retry.log) · [QMD](receipts/graph-qmd.log)
- Before and after fingerprints matched for the installed umbrella, workspace umbrella, and canonical OKF corpus. [Fingerprints](receipts/integrity.json) · [Corpus maintainer notes](corpus-notes.md)
