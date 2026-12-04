# Build wasm-reference

Build the `wasm-reference` Agent Skill in this session. Answer Wasm tool, runtime, API and binding lookup questions from the shared corpus. Return the requested fact or command, its scope, and a precise source. Maintain the suite’s reference navigation. Deliver the skill, its runnable evidence and its discovery test.

## Workspace and ownership

Use `/Users/asmith/Documents/ChatGPT/Skills` as the workspace. Read `/Users/asmith/.agents/skills/wasm-engineering/SKILL.md`, its named references, fixture READMEs, flow criteria and applicable receipts as **read-only extraction input**. Run commands that write caches, generated modules, metadata or reports on scratch copies. Leave the installed skill and the original workspace skill intact. Use Skill Creator for the entry point and validator, and the local `okf-open-knowledge-format` skill for the shared document contract.

The existing workspace checkout at `/Users/asmith/Documents/ChatGPT/Skills/wasm-engineering/docs/refs/` is the **single canonical OKF corpus**. Preserve its OKF v0.3 root, original UUIDs, source IDs, citations, review and verification history. Use the same root for OpenLore graph resolution and QMD indexing. Link the new entry directly to relevant guides through `docs/refs/…`. Create a relative directory symlink named `docs/refs` in your candidate pointing at that canonical root. Use a relative link to the shared example tree if the skill needs runnable fixtures. Verify the resolved paths in the staged installation. For an environment without usable symlinks, generate a disposable view from the same source, preserve its layout and compare file hashes. Keep copies and indexes out of the maintained corpus. Record proposed document changes with source evidence in your role’s QA directory for the corpus maintainer.

Write your candidate to `wasm/skills/wasm-reference/` and its tests, fixtures and receipts to `wasm/qa/wasm-reference/`. Use private scratch for builds, local servers, experimental failures and disposable chat projects. Keep shared corpus, harness code, sibling candidates and global skill registrations intact. Existing external references and historical receipts are starting evidence. Record host, target, binary format, compiler/tool/runtime versions and, for Workers, compatibility date and flags for each new result. Use local fixtures for forward tests.

## Evidence and implementation

Read these paths relative to the installed read-only source:

- `tests/flows/TAXONOMY.md`
- `docs/refs/index.md`
- `docs/refs/guides/glossary.md`
- `docs/refs/wasm/hosts.md`
- `docs/refs/wasm/tools/maintenance.md`
- `docs/refs/wasm/component-compose.md`
- `maintainers/README.md`

Provide direct lookup routes for compiler flags, module/component inspection commands, Workers runtime APIs, WASI and WIT interfaces, Rust bindings, and tool-version questions. Distinguish the old maintainer tools page from end-user tool documentation. Prefer the relevant primary documentation or matching tool help. Record superseded claims, uncertain versions and coverage gaps. A request to actually modify, diagnose, tune or run an artifact belongs to the corresponding workflow.

Write a concise `SKILL.md` with the exact name `wasm-reference`, an outcome-specific discovery description, and direct relative links to the relevant canonical guides. Keep implicit selection enabled. Put any additional implementation instructions in this skill when they are unique to its role. Run Skill Creator’s `scripts/quick_validate.py` on the actual candidate and check every guide and example link from its staged location.

**Exercise the workflow.** Answer a versioned TinyGo flag lookup, a wasm-tools component-interface lookup and a Rust or Workers binding lookup. Reach the exact upstream source or checked --help output. Use one unknown-version query to show how the answer qualifies the claim. Check the pinned OKF v0.3 validator, one graph root, OpenLore serving and QMD retrieval separately against the canonical tree or a verified scratch view. Record the QMD collection, model revision and the retrieved relative path.

**Prove the Wasm handoff.** Give a build or design consumer the source UUID, relative document path, source ID, versioned claim and exact lookup. Resolve each citation in a clean view; an unknown or unsupported version must be visible to the consumer.

## Publish the shared QA inputs

You own `wasm/qa/indexer/` in addition to this skill and its QA directory. Stage the seam skill and run the full native `uv run regression.py run` at least once. Assemble its generated v1 bundle and all downstream architecture/planning fixtures in a temporary tree. Include the legacy compatibility case, raw application and requirements files, sparse design, input files, and generated plan. Use relative paths in a fixture map keyed by the shell variable names below. Preserve cross-bundle link targets, check in a second directory after relocation, and publish one completed, hash-pinned snapshot atomically under `wasm/qa/indexer/`. Include `fixtures.json` mapping the exact keys below to paths relative to that directory, plus a SHA-256 manifest. Record generator revisions, commands and any compatibility-derived fixture. This lets the other ten sessions each execute the regression and handoff checkers without eleven independent fixture generations.

Check the source and candidate navigation in their real layouts. Use the source’s pinned validator and graph tooling in scratch for corpus-wide checks. Verify every role link you publish reaches the same OKF record from inside a staged project. Keep lookup usable via ordinary Markdown when a search service is unavailable.

## Check the Indexer regression and both handoff tests

Run these checks in this session. The existing Indexer is the **Document Search microservice fixture**. It exercises discovery manifests, stable record IDs, relative links and downstream consumers. Wasm compatibility and execution have separate checks below.

From the Skills workspace, stage the harness with its shared validator in a fresh directory:

```sh
workspace='/Users/asmith/Documents/ChatGPT/Skills'
micro="$workspace/microservices"
scratch="$(mktemp -d)"
stage="$scratch/microservice-seams"
python3 "$micro/shared/stage_skill.py" microservice-seams "$stage"
```

1. Read `$stage/tests/indexer/test-guide.md` and `$micro/shared/bundle-format.md`. Use a private copy of the complete relocatable fixture set from `wasm/qa/indexer/` if available, including its native v1 Indexer baseline. Check its recorded hashes first. Otherwise follow the generation steps in `microservices/skills/microservice-architecture/tests/verification.md` using **new scratch paths**, the staged seam skill, and the current architecture and planning candidates. Run `uv run regression.py run` in the staged `tests/indexer/` to generate a native v1 fixture. Preserve an authentic legacy index or label an envelope-free compatibility copy as a test fixture. Keep local sources beside the bundles so relative inputs and links survive relocation.
2. Set `v1`, `legacy`, `evaluate`, `refactor`, `current`, `greenfield`, `requirements`, `sparse`, and `plan` to the corresponding actual paths listed in `fixtures.json` relative to the root of the private copy. If generating them yourself, use the cases in the verification guide, including its sparse evaluation and raw design. The planning handoff below reads the refactor as its input.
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

Save the following two user messages verbatim in `wasm/qa/wasm-reference/case.json`. Use the same keys in all sessions: `schema_version` (integer 1), `skill`, `positive`, `nearby`, `nearby_expected`, and `fixture_recipe` (relative path to instructions for preparing both cases). Set `skill` to `wasm-reference` and `nearby_expected` to `wasm-build`. Keep the expected routes and evaluator notes outside each test chat.

**Positive**

> Which TinyGo build mode does the documented Worker example use for a reactor, and where is that flag documented? I only need the versioned reference.

**Nearby**

> Compile this TinyGo reactor and give me the .wasm and matching JavaScript shim.

**Raw inputs.** For the lookup give only the natural question. For the nearby case provide unbuilt TinyGo source and its pinned lockfile. Include reproducible preparation steps, exact versions and test-specific observable assertions in the fixture recipe. Preserve the actual raw inputs or the source locations and hashes needed to regenerate them.

Stage the candidate and available siblings under a disposable project’s `.agents/skills/`. Use links to the candidates or a generated layout that resolves every referenced file. Confirm a new Codex chat actually discovers the staged paths, and keep the normally installed umbrella and other relevant skills enabled so they can compete. Use separate new chats, for example separate `codex exec --ephemeral --json --skip-git-repo-check --sandbox workspace-write -C <project> <user-message>` invocations. Give each chat only its neutral raw inputs. Capture the chat or thread ID, model, visible candidates, exact prompt, skill file actually opened, guide reached and observed result. An explicit skill invocation or a self-reported choice is insufficient. Fix misrouting in the owned candidate and rerun. If the nearby candidate is still being built, record the interim observed route and leave final competition to the full-family run.

## Deliver the session evidence

Report the candidate path, selected guide, exact commands and exit codes, actual inputs and outputs, source revision or hashes, and residual evidence gaps. Record the installed source and canonical corpus fingerprints before and after the work and investigate any difference without overwriting another session’s work. Keep per-test statuses explicit, including blocked prerequisites. Historical receipts, a skill-listing result, a search hit and a fresh execution establish different things.
