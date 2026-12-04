# Build wasm-debugging

Build the `wasm-debugging` Agent Skill in this session. Localize an observed failure to a phase and support the next diagnostic action with a discriminating signal or a verified recovery. Deliver the skill, its runnable evidence and its discovery test.

## Workspace and ownership

Use `/Users/asmith/Documents/ChatGPT/Skills` as the workspace. Read `/Users/asmith/.agents/skills/wasm-engineering/SKILL.md`, its named references, fixture READMEs, flow criteria and applicable receipts as **read-only extraction input**. Run commands that write caches, generated modules, metadata or reports on scratch copies. Leave the installed skill and the original workspace skill intact. Use Skill Creator for the entry point and validator, and the local `okf-open-knowledge-format` skill for the shared document contract.

The existing workspace checkout at `/Users/asmith/Documents/ChatGPT/Skills/wasm-engineering/docs/refs/` is the **single canonical OKF corpus**. Preserve its OKF v0.3 root, original UUIDs, source IDs, citations, review and verification history. Use the same root for OpenLore graph resolution and QMD indexing. Link the new entry directly to relevant guides through `docs/refs/…`. Create a relative directory symlink named `docs/refs` in your candidate pointing at that canonical root. Use a relative link to the shared example tree if the skill needs runnable fixtures. Verify the resolved paths in the staged installation. For an environment without usable symlinks, generate a disposable view from the same source, preserve its layout and compare file hashes. Keep copies and indexes out of the maintained corpus. Record proposed document changes with source evidence in your role’s QA directory for the corpus maintainer.

Write your candidate to `wasm/skills/wasm-debugging/` and its tests, fixtures and receipts to `wasm/qa/wasm-debugging/`. Use private scratch for builds, local servers, experimental failures and disposable chat projects. Keep shared corpus, harness code, sibling candidates and global skill registrations intact. Existing external references and historical receipts are starting evidence. Record host, target, binary format, compiler/tool/runtime versions and, for Workers, compatibility date and flags for each new result. Use local fixtures for forward tests.

## Evidence and implementation

Read these paths relative to the installed read-only source:

- `tests/flows/08-diagnose-and-observe.md`
- `docs/refs/guides/diagnose.md`
- `docs/refs/cloudflare/compatibility-upgrades.md`
- `docs/refs/cloudflare/release-and-observe.md`
- `examples/diagnose/README.md`
- `examples/worker-compat/README.md`

Differentiate decoding, validation, linking, instantiation, guest initialization, export invocation and host binding/state failures. Use artifact identity and runtime/compiler versions to compare a failing run with a matched control. When diagnosing an operational signal, correlate the request with the actual Worker version and distinguish replay from newly observed telemetry.

Write a concise `SKILL.md` with the exact name `wasm-debugging`, an outcome-specific discovery description, and direct relative links to the relevant canonical guides. Keep implicit selection enabled. Put any additional implementation instructions in this skill when they are unique to its role. Run Skill Creator’s `scripts/quick_validate.py` on the actual candidate and check every guide and example link from its staged location.

**Exercise the workflow.** Run the truncated module and missing-import cases and collect distinct failure observations. For a valid module with a mismatched loader, inspect the actual imports, apply the smallest grounded repair, and rerun the original entry point. Describe one observation that would disprove the diagnosis.

**Prove the Wasm handoff.** Pass testing the original failure, bytes or digest, raw exception, phase, failing command, confirmed repair and a working control. Reproduce one failure and one success from these records in a clean directory.

## Check the Indexer regression and both handoff tests

Run these checks in this session. The existing Indexer is the **Document Search microservice fixture**. It exercises discovery manifests, stable record IDs, relative links and downstream consumers. Wasm compatibility and execution have separate checks below.

Download the [published Indexer snapshot](https://github.com/aRustyDev/agents/tree/929d4dd61a2fa7e9dd2526b3ef429e779cf20553/tests/wasm/indexer) into private scratch. The setup pins the publication commit, checks the SHA-256 of `SHA256SUMS`, then checks every file listed in the manifest before staging the harness.

```sh
workspace='/Users/asmith/Documents/ChatGPT/Skills'
micro="$workspace/microservices"
scratch="$(mktemp -d)" || exit "$?"
stage="$scratch/microservice-seams"
indexer="$scratch/indexer"
indexer_revision='929d4dd61a2fa7e9dd2526b3ef429e779cf20553'

curl -fsSL --retry 2 --max-time 180 \
  "https://codeload.github.com/aRustyDev/agents/tar.gz/$indexer_revision" \
  -o "$scratch/agents.tar.gz" &&
tar -xzf "$scratch/agents.tar.gz" -C "$scratch" --strip-components 3 \
  "agents-$indexer_revision/tests/wasm/indexer" &&
(
  cd "$indexer" &&
  printf '%s  SHA256SUMS\n' '5bc39a69f6adaedc9749f9d6db9f7554a60fad4b7eae081017ef5a73030036a9' |
    shasum -a 256 -c - &&
  shasum -a 256 -c SHA256SUMS
) || exit "$?"

python3 "$micro/shared/stage_skill.py" microservice-seams "$stage" || exit "$?"
```

1. Record the snapshot commit and both checksum results. If download, extraction, or either checksum check fails, record the exit status and diagnostic and stop the Indexer regression and handoff checks. Continue independent Wasm work. Use the verified snapshot as the fixture input and keep its directory layout intact.
2. Read `$stage/tests/indexer/test-guide.md` and `$micro/shared/bundle-format.md`. Set `v1`, `legacy`, `evaluate`, `refactor`, `current`, `greenfield`, `requirements`, `sparse`, and `plan` to the paths in `$indexer/fixtures.json`, resolved relative to `$indexer`. The planning handoff below reads the refactor as its input.
3. Run the original assertions on a private copy. Preserve both Healthy/Ready edits and both viewport widths. Install the guide’s matching Playwright Chromium if needed. Capture **each** exit status and diagnostic.

```sh
(cd "$stage/tests/indexer" && uv run regression.py check "$v1")
python3 "$micro/shared/validate_bundle.py" "$v1"
python3 "$micro/skills/microservice-architecture/tests/check_handoffs.py" \
  --seams "$v1" --legacy "$legacy" --evaluate "$evaluate" --refactor "$refactor" \
  --current-state "$current" --greenfield "$greenfield" --requirements "$requirements" \
  --sparse-evaluate "$sparse" --plan "$plan"
python3 "$micro/skills/microservice-planning/tests/check_handoff.py" "$plan" "$refactor/index.md"
```

4. Check a handoff containing **this candidate’s actual output**. Carry its versioned receipt or source citation into a downstream consumer and perform the role-specific check below. Also package a small scratch evaluation and consumer plan using the existing v1 specification. Give the evaluation an anchored finding and the plan a task linked to that finding. List the real evidence file in the evaluation manifest and cite the evaluation index in the plan’s inputs. For this format test, add the verified Indexer index as a second plan input and link to a real upstream record in a separate task explaining the handoff. Use `app-document-search` for the test envelope and label the Wasm exercise as synthetic so the plan makes no claim about the Indexer implementation. Run `validate_bundle.py` on both bundles and `python3 "$micro/skills/microservice-planning/tests/check_handoff.py" "$role_plan" "$role_evaluation/index.md" "$v1/index.md"`, setting the two `role_…` paths to your scratch outputs. In a fresh copy, break the target anchor and require the checker to fail. Keep this adapter in QA. Use native Wasm artifacts and OKF documents for normal skill use.

## Test actual Codex selection

Save the following two user messages verbatim in `wasm/qa/wasm-debugging/case.json`. Use the same keys in all sessions: `schema_version` (integer 1), `skill`, `positive`, `nearby`, `nearby_expected`, and `fixture_recipe` (relative path to instructions for preparing both cases). Set `skill` to `wasm-debugging` and `nearby_expected` to `wasm-artifacts`. Keep the expected routes and evaluator notes outside each test chat.

**Positive**

> This valid .wasm instantiates in one harness but gives a LinkError in our Worker. Find the failing import and prove the fix against the same binary.

**Nearby**

> Inventory the imports and exports of these two binaries and identify which one is a component.

**Raw inputs.** Give the positive case a runnable local good/bad loader pair with the same guest. Give the nearby case unlabeled binaries. Include reproducible preparation steps, exact versions and test-specific observable assertions in the fixture recipe. Preserve the actual raw inputs or the source locations and hashes needed to regenerate them.

Stage the candidate and available siblings under a disposable project’s `.agents/skills/`. Use links to the candidates or a generated layout that resolves every referenced file. Confirm a new Codex chat actually discovers the staged paths, and keep the normally installed umbrella and other relevant skills enabled so they can compete. Use separate new chats, for example separate `codex exec --ephemeral --json --skip-git-repo-check --sandbox workspace-write -C <project> <user-message>` invocations. Give each chat only its neutral raw inputs. Capture the chat or thread ID, model, visible candidates, exact prompt, skill file actually opened, guide reached and observed result. An explicit skill invocation or a self-reported choice is insufficient. Fix misrouting in the owned candidate and rerun. If the nearby candidate is still being built, record the interim observed route and leave final competition to the full-family run.

## Deliver the session evidence

Report the candidate path, selected guide, exact commands and exit codes, actual inputs and outputs, source revision or hashes, and residual evidence gaps. Record the installed source and canonical corpus fingerprints before and after the work and investigate any difference without overwriting another session’s work. Keep per-test statuses explicit, including blocked prerequisites. Historical receipts, a skill-listing result, a search hit and a fresh execution establish different things.
