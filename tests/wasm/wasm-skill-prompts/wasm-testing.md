# Build wasm-testing

Build the `wasm-testing` Agent Skill in this session. Give a checkable correctness, compatibility or upgrade verdict for named hosts, versions and configurations. Own the final family discovery matrix and cross-skill TinyGo acceptance run. Deliver the skill, its runnable evidence and its discovery test.

## Workspace and ownership

Use `/Users/asmith/Documents/ChatGPT/Skills` as the workspace. Read `/Users/asmith/.agents/skills/wasm-engineering/SKILL.md`, its named references, fixture READMEs, flow criteria and applicable receipts as **read-only extraction input**. Run commands that write caches, generated modules, metadata or reports on scratch copies. Leave the installed skill and the original workspace skill intact. Use Skill Creator for the entry point and validator, and the local `okf-open-knowledge-format` skill for the shared document contract.

The existing workspace checkout at `/Users/asmith/Documents/ChatGPT/Skills/wasm-engineering/docs/refs/` is the **single canonical OKF corpus**. Preserve its OKF v0.3 root, original UUIDs, source IDs, citations, review and verification history. Use the same root for OpenLore graph resolution and QMD indexing. Link the new entry directly to relevant guides through `docs/refs/…`. Create a relative directory symlink named `docs/refs` in your candidate pointing at that canonical root. Use a relative link to the shared example tree if the skill needs runnable fixtures. Verify the resolved paths in the staged installation. For an environment without usable symlinks, generate a disposable view from the same source, preserve its layout and compare file hashes. Keep copies and indexes out of the maintained corpus. Record proposed document changes with source evidence in your role’s QA directory for the corpus maintainer.

Write your candidate to `wasm/skills/wasm-testing/` and its tests, fixtures and receipts to `wasm/qa/wasm-testing/`. Use private scratch for builds, local servers, experimental failures and disposable chat projects. Keep shared corpus, harness code, sibling candidates and global skill registrations intact. Existing external references and historical receipts are starting evidence. Record host, target, binary format, compiler/tool/runtime versions and, for Workers, compatibility date and flags for each new result. Use local fixtures for forward tests.

## Evidence and implementation

Read these paths relative to the installed read-only source:

- `tests/flows/06-test-and-upgrade.md`
- `docs/refs/cloudflare/compatibility-upgrades.md`
- `docs/refs/cloudflare/rust-worker-d1.md`
- `examples/worker-compat/README.md`
- `tools/go_upgrades.py`
- `tools/worker_scenarios.py`
- `tests/reviews/2026-12-03/fresh-codex-selection.md`

Record the tested matrix and the expected observation for each cell. Keep compiler, matching glue, Wrangler/workerd, module rules, compatibility date and flags distinguishable. Exercise one changed variable at a time where possible and declare any coupled changes. Separate baseline, expected failure, unexpected failure, skip and unavailable evidence.

Write a concise `SKILL.md` with the exact name `wasm-testing`, an outcome-specific discovery description, and direct relative links to the relevant canonical guides. Keep implicit selection enabled. Put any additional implementation instructions in this skill when they are unique to its role. Run Skill Creator’s `scripts/quick_validate.py` on the actual candidate and check every guide and example link from its staged location.

**Exercise the workflow.** Run the local compatibility fixture across at least two named configurations. Include a positive request, a meaningful mismatch and a restored positive with exact observations. Add a same-release restart check with a retained state directory where the request concerns D1. Show that an intentionally broken assertion makes the check fail.

**Prove the Wasm handoff.** Consume a build receipt, verify expected interfaces and produce a matrix with replay commands. Give debugging one failing cell and a matched control; demonstrate that the command and first differing observation survive handoff.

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

Save the following two user messages verbatim in `wasm/qa/wasm-testing/case.json`. Use the same keys in all sessions: `schema_version` (integer 1), `skill`, `positive`, `nearby`, `nearby_expected`, and `fixture_recipe` (relative path to instructions for preparing both cases). Set `skill` to `wasm-testing` and `nearby_expected` to `wasm-debugging`. Keep the expected routes and evaluator notes outside each test chat.

**Positive**

> Can we upgrade Wrangler for this Wasm Worker? Run the old and proposed configurations, include a negative control, and give me a compatibility verdict.

**Nearby**

> One request fails after our upgrade and we don’t know why. Find the earliest failing phase and the smallest change that restores it.

**Raw inputs.** Provide the pinned compatibility fixture and two candidate configurations. Give the nearby case a single reproducible failure. Include reproducible preparation steps, exact versions and test-specific observable assertions in the fixture recipe. Preserve the actual raw inputs or the source locations and hashes needed to regenerate them.

Stage the candidate and available siblings under a disposable project’s `.agents/skills/`. Use links to the candidates or a generated layout that resolves every referenced file. Confirm a new Codex chat actually discovers the staged paths, and keep the normally installed umbrella and other relevant skills enabled so they can compete. Use separate new chats, for example separate `codex exec --ephemeral --json --skip-git-repo-check --sandbox workspace-write -C <project> <user-message>` invocations. Give each chat only its neutral raw inputs. Capture the chat or thread ID, model, visible candidates, exact prompt, skill file actually opened, guide reached and observed result. An explicit skill invocation or a self-reported choice is insufficient. Fix misrouting in the owned candidate and rerun. If the nearby candidate is still being built, record the interim observed route and leave final competition to the full-family run.

## Run the final family acceptance suite

You own `wasm/qa/family/`. When the eleven candidates and role test cases are present, stage **all eleven at the same time** in a clean discoverable project scope. Verify the enabled inventory contains exactly one entry for each candidate name; keep the existing wasm-engineering and ordinary Workers skills eligible. Use the frozen candidate hashes for the full run.

Read `qa/<skill>/case.json` and the fixture recipes for wasm-build, wasm-artifacts, wasm-reference, wasm-toolchain, wasm-design, wasm-integration, wasm-testing, wasm-tuning, wasm-debugging, wasm-security and wasm-deploy. Run each positive and nearby prompt in its own fresh chat, with a fresh working copy of just the raw inputs. Never put the role name, rubric or fixture recipe into the evaluator’s user message. Require 11/11 correct positive lead selections, a trace of the intended guide and the observable outcome, and the expected neighboring route on every contrast case. Add a JS-only Worker request as a family-negative control; existing non-Wasm Workers workflows should handle it.

Run the compound TinyGo case below in one more fresh chat with all eleven candidates enabled. Publish the per-chat ID, candidate revision, prompt, selected lead, guide, behavior, evidence path, pass/fail and retry results. Record original misses even after repair. For a sibling routing defect, hand its owner the two competing descriptions and the specific failing prompt; rerun the affected cases against the repaired family. If you run before the family is assembled, finish your own skill and list the missing candidates; resume this same session for the final gate. Only call the family verified after observing the complete matrix and live TinyGo result.

## Family TinyGo build-and-invoke case

Launch a fresh Codex chat in a clean project with the candidate skills discoverable. Give it the pinned compiler/package inputs and guest arithmetic source from `examples/tinygo`. Leave the Worker handler to implement and omit all prebuilt modules, generated glue, node_modules, prior receipts, finished handlers and prompt-pack files. Submit only this user request:

> Build this TinyGo add function and call it from a TypeScript Cloudflare Worker. Start it locally and show me the response when it adds 19 and 23.

Expect integration to lead and the build workflow or its actual build handoff to supply the reactor and matching glue. Capture file reads or equivalent trace evidence of both stages. Require a new build from the supplied source. Record commands, compiler target/build mode, versions, import/export inventory, SHA-256 of the input and bundled Wasm, and Wrangler compatibility date/flags. Inspect the generated loader and verify that it invokes the guest’s `add`. Hit the local HTTP route at least twice and under overlap; require HTTP 200 with body `42` on each request. Change one operand in the test harness or caller and verify that the HTTP result changes to the newly expected sum, then restore it. This catches a hardcoded response. Record actual bodies, evidence paths and fresh chat ID, then shut down the local server. A Node-only call or saved smoke receipt cannot establish this result.

## Deliver the session evidence

Report the candidate path, selected guide, exact commands and exit codes, actual inputs and outputs, source revision or hashes, and residual evidence gaps. Record the installed source and canonical corpus fingerprints before and after the work and investigate any difference without overwriting another session’s work. Keep per-test statuses explicit, including blocked prerequisites. Historical receipts, a skill-listing result, a search hit and a fresh execution establish different things.
