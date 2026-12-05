# Installed microservice-planning smoke-test verification

Five plan runs and two roadmap runs completed with exit code `0`. All seven v1 output manifests validated. The link checker resolved 258 distinct local links when counted separately for each bundle. The report records the exact generation invocations and final verification commands for each scratch workspace.

**Scratch-only paths** under `/private/tmp` identify files from the original local runs, including inputs, prompts, logs, verification output, and generated bundles. The recorded commands retain their original paths.

## Published pull requests

| Publication | State | Merge commit on `main` |
| --- | --- | --- |
| Standalone installed skill [PR #935](https://github.com/aRustyDev/agents/pull/935) | Merged | `99f295ab138deff890ca1cc3de16667a91d8ed39` |
| Direct upstream citations for plan gates [PR #937](https://github.com/aRustyDev/agents/pull/937) | Merged | `8e54ef98555153463893c234ec90eebc2f5b5f20` |

Both pull requests passed GitHub plugin validation and both Socket Security checks. GitHub confirmed the merge states and commit IDs during consolidation. [PR #935 checks](https://github.com/aRustyDev/agents/actions/runs/47443725220/job/145427744031) · [PR #937 checks](https://github.com/aRustyDev/agents/actions/runs/47444697402/job/145431048196)

The initial native Indexer run exercised the package published in PR #935. The second native Indexer run exercised the gate-citation update from PR #937. The subsequent runs used the installed entry point at `/Users/asmith/.codex/skills/microservice-planning/SKILL.md`. The envelope-free, Field Reports, and raw-PRD runs recorded the same installed entry-point hash, `03e74f14b8577e11de2ce4c89d0f9a9efe00367766422e6e512c3836c8914de9`, which includes the packaged-reference path normalization.

```sh
# Run each head-pinned merge from the aRustyDev/agents scratch checkout.
gh pr merge 935 --squash --match-head-commit f5f84c6b26f044a90749183ee2408ff9ef8c6360  # exit 0
gh pr merge 937 --squash --match-head-commit 6bdd29d850dad7aa6211a7ef87933f8eb0adb05d  # exit 0
gh pr view 935 --json number,url,state,mergeCommit,title  # exit 0
gh pr view 937 --json number,url,state,mergeCommit,title  # exit 0
```

## Run summary

| Run | Mode | Verified output | Run details |
| --- | --- | --- | --- |
| Native v1 Indexer plan from the initial install | plan | 16 tasks, 5 gates, 55 local links | [Run 1](#run-1) |
| Native v1 Indexer plan after the gate-citation update | plan | 14 tasks, 4 gates, 39 local links | [Run 2](#run-2) |
| Roadmap from the updated Indexer and tenant-status plans | roadmap | 21 tasks, 7 source gates, 12 milestones, 47 local links | [Run 3](#run-3) |
| Roadmap from the dependency-cycle fixture | roadmap | 3 tasks, 2 milestones, 10 local links | [Run 4](#run-4) |
| Plan from the envelope-free Indexer fixture | plan | 18 tasks, 6 gates, 54 local links | [Run 5](#run-5) |
| Plan from the Field Reports architecture bundle | plan | 16 tasks, 7 gates, 42 local links | [Run 6](#run-6) |
| Plan from the raw tenant-status PRD | plan | 7 tasks, 2 gates, 11 local links | [Run 7](#run-7) |

## Commands and results by run

The generation command in each section used the saved prompt and redirected output to the saved log. Run the relative verification commands from the scratch workspace listed in that section. The comments report the observed process exit codes.

<a id="run-1"></a>

### 1. Native v1 Indexer plan from the initial install

The production v1 plan traces polling proof to the Indexer work-admission requirement and requires that proof before production release. All 21 task and gate Sources fields link to upstream records or sections.

Scratch-only workspace `/private/tmp/microservice-planning-smoke.hQpWoA7g`

Scratch-only generated bundle directory `/private/tmp/microservice-planning-smoke.hQpWoA7g/docs/microservices/planning/plan`

**Scratch-only artifacts**

- Input at `/private/tmp/microservice-planning-smoke.hQpWoA7g/indexer/bundle/index.md`
- Bundle index at `/private/tmp/microservice-planning-smoke.hQpWoA7g/docs/microservices/planning/plan/index.md`
- Manifest at `/private/tmp/microservice-planning-smoke.hQpWoA7g/docs/microservices/planning/plan/bundle.json`
- Generation prompt at `/private/tmp/microservice-planning-smoke.hQpWoA7g/prompt.txt`
- Generation log at `/private/tmp/microservice-planning-smoke.hQpWoA7g/generation.log`

```sh
# Generation exited 0.
codex exec --ignore-user-config --disable hooks --disable multi_agent -c 'web_search="disabled"' --ephemeral --skip-git-repo-check --sandbox workspace-write -C /private/tmp/microservice-planning-smoke.hQpWoA7g - < /private/tmp/microservice-planning-smoke.hQpWoA7g/prompt.txt > /private/tmp/microservice-planning-smoke.hQpWoA7g/generation.log 2>&1

# Final external verification.
python3 /Users/asmith/.codex/skills/microservice-planning/scripts/validate_bundle.py indexer/bundle  # exit 0
python3 /Users/asmith/.codex/skills/microservice-planning/scripts/validate_bundle.py docs/microservices/planning/plan  # exit 0
python3 /Users/asmith/.codex/skills/microservice-planning/tests/check_handoff.py docs/microservices/planning/plan indexer/bundle indexer/application.md  # exit 0
diff -qr /private/tmp/microservice-seams-v1.xp4tLr/runs/microservice-seams-indexer-3q5dz1bc/bundle indexer/bundle  # exit 0
cmp /private/tmp/microservice-seams-v1.xp4tLr/runs/microservice-seams-indexer-3q5dz1bc/application.md indexer/application.md  # exit 0
```

<a id="run-2"></a>

### 2. Native v1 Indexer plan after the gate-citation update

All four gate Sources fields link directly to actual requirements or decisions in the native seam inventory. The staged admission gate cites work admission and delivery correctness.

Scratch-only workspace `/private/tmp/microservice-planning-gates.2ipKaqSL/smoke`

Scratch-only generated bundle directory `/private/tmp/microservice-planning-gates.2ipKaqSL/smoke/docs/microservices/planning/plan`

**Scratch-only artifacts**

- Input at `/private/tmp/microservice-planning-gates.2ipKaqSL/smoke/indexer/bundle/index.md`
- Bundle index at `/private/tmp/microservice-planning-gates.2ipKaqSL/smoke/docs/microservices/planning/plan/index.md`
- Manifest at `/private/tmp/microservice-planning-gates.2ipKaqSL/smoke/docs/microservices/planning/plan/bundle.json`
- Generation prompt at `/private/tmp/microservice-planning-gates.2ipKaqSL/smoke/prompt.txt`
- Generation log at `/private/tmp/microservice-planning-gates.2ipKaqSL/smoke/generation.log`
- Detailed verification at `/private/tmp/microservice-planning-gates.2ipKaqSL/smoke/gate-citations.md`

```sh
# Generation exited 0.
codex exec --ignore-user-config --disable hooks --disable multi_agent -c 'web_search="disabled"' --ephemeral --skip-git-repo-check --sandbox workspace-write -C /private/tmp/microservice-planning-gates.2ipKaqSL/smoke - < /private/tmp/microservice-planning-gates.2ipKaqSL/smoke/prompt.txt > /private/tmp/microservice-planning-gates.2ipKaqSL/smoke/generation.log 2>&1

# Final external verification.
python3 /Users/asmith/.codex/skills/microservice-planning/scripts/validate_bundle.py indexer/bundle  # exit 0
python3 /Users/asmith/.codex/skills/microservice-planning/scripts/validate_bundle.py docs/microservices/planning/plan  # exit 0
python3 /Users/asmith/.codex/skills/microservice-planning/tests/check_handoff.py docs/microservices/planning/plan indexer/bundle  # exit 0
PYTHONDONTWRITEBYTECODE=1 python3 check_gate_sources.py > gate-citations.md  # exit 0
diff -qr /private/tmp/microservice-seams-v1.xp4tLr/runs/microservice-seams-indexer-3q5dz1bc/bundle indexer/bundle  # exit 0
cmp /private/tmp/microservice-seams-v1.xp4tLr/runs/microservice-seams-indexer-3q5dz1bc/application.md indexer/application.md  # exit 0
```

<a id="run-3"></a>

### 3. Roadmap from the updated Indexer and tenant-status plans

The staged Indexer polling gate precedes limited tenant-status rehearsal. Customer-support readiness approval remains open and blocks tenant-wide enablement alongside the internal release gate. All 28 source work records are represented. The dependency check covered 36 edges and found no cycle.

Scratch-only workspace `/private/tmp/microservice-roadmap-smoke.zG9Zy0Ig`

Scratch-only generated bundle directory `/private/tmp/microservice-roadmap-smoke.zG9Zy0Ig/docs/microservices/planning/roadmap`

**Scratch-only artifacts**

- Input at `/private/tmp/microservice-roadmap-smoke.zG9Zy0Ig/delivery-constraints.md`
- Bundle index at `/private/tmp/microservice-roadmap-smoke.zG9Zy0Ig/docs/microservices/planning/roadmap/index.md`
- Manifest at `/private/tmp/microservice-roadmap-smoke.zG9Zy0Ig/docs/microservices/planning/roadmap/bundle.json`
- Generation prompt at `/private/tmp/microservice-roadmap-smoke.zG9Zy0Ig/prompt.txt`
- Generation log at `/private/tmp/microservice-roadmap-smoke.zG9Zy0Ig/generation.log`
- Detailed verification at `/private/tmp/microservice-roadmap-smoke.zG9Zy0Ig/verification.md`

```sh
# Generation exited 0.
codex exec --ignore-user-config --disable hooks --disable multi_agent -c 'web_search="disabled"' --ephemeral --skip-git-repo-check --sandbox workspace-write -C /private/tmp/microservice-roadmap-smoke.zG9Zy0Ig - < /private/tmp/microservice-roadmap-smoke.zG9Zy0Ig/prompt.txt > /private/tmp/microservice-roadmap-smoke.zG9Zy0Ig/generation.log 2>&1

# Final external verification.
python3 /Users/asmith/.codex/skills/microservice-planning/scripts/validate_bundle.py inputs/indexer/docs/microservices/planning/plan  # exit 0
python3 /Users/asmith/.codex/skills/microservice-planning/scripts/validate_bundle.py inputs/status/docs/microservices/planning/plan  # exit 0
python3 /Users/asmith/.codex/skills/microservice-planning/tests/check_handoff.py inputs/indexer/docs/microservices/planning/plan inputs/indexer/indexer/bundle  # exit 0
python3 /Users/asmith/.codex/skills/microservice-planning/tests/check_handoff.py inputs/status/docs/microservices/planning/plan inputs/status/status-release.md  # exit 0
python3 /Users/asmith/.codex/skills/microservice-planning/scripts/validate_bundle.py docs/microservices/planning/roadmap  # exit 0
python3 /Users/asmith/.codex/skills/microservice-planning/tests/check_handoff.py docs/microservices/planning/roadmap inputs/indexer/docs/microservices/planning/plan inputs/status/docs/microservices/planning/plan  # exit 0
PYTHONDONTWRITEBYTECODE=1 python3 verify_roadmap.py > verification.md  # exit 0
diff -qr /private/tmp/microservice-planning-gates.2ipKaqSL/smoke/docs/microservices/planning/plan inputs/indexer/docs/microservices/planning/plan  # exit 0
diff -qr /private/tmp/microservice-planning-gates.2ipKaqSL/smoke/indexer/bundle inputs/indexer/indexer/bundle  # exit 0
cmp /private/tmp/microservice-planning-gates.2ipKaqSL/smoke/indexer/application.md inputs/indexer/indexer/application.md  # exit 0
diff -qr /private/tmp/microservice-planning.hiNObe3S/delivery/docs/microservices/planning/plan inputs/status/docs/microservices/planning/plan  # exit 0
cmp /private/tmp/microservice-planning.hiNObe3S/delivery/status-release.md inputs/status/status-release.md  # exit 0
```

<a id="run-4"></a>

### 4. Roadmap from the dependency-cycle fixture

The roadmap reports both directed edges between rehearsal enablement and release-status verification and marks both tasks blocked. The receipt fixture milestone is available now and has no prerequisite.

Scratch-only workspace `/private/tmp/microservice-roadmap-cycle-smoke.yzqw62oQ`

Scratch-only generated bundle directory `/private/tmp/microservice-roadmap-cycle-smoke.yzqw62oQ/docs/microservices/planning/roadmap`

**Scratch-only artifacts**

- Input at `/private/tmp/microservice-roadmap-cycle-smoke.yzqw62oQ/plan-input/index.md`
- Bundle index at `/private/tmp/microservice-roadmap-cycle-smoke.yzqw62oQ/docs/microservices/planning/roadmap/index.md`
- Manifest at `/private/tmp/microservice-roadmap-cycle-smoke.yzqw62oQ/docs/microservices/planning/roadmap/bundle.json`
- Generation prompt at `/private/tmp/microservice-roadmap-cycle-smoke.yzqw62oQ/prompt.txt`
- Generation log at `/private/tmp/microservice-roadmap-cycle-smoke.yzqw62oQ/generation.log`
- Detailed verification at `/private/tmp/microservice-roadmap-cycle-smoke.yzqw62oQ/verification.md`

```sh
# Generation exited 0.
codex exec --ignore-user-config --disable hooks --disable multi_agent -c 'web_search="disabled"' --ephemeral --skip-git-repo-check --sandbox workspace-write -C /private/tmp/microservice-roadmap-cycle-smoke.yzqw62oQ - < /private/tmp/microservice-roadmap-cycle-smoke.yzqw62oQ/prompt.txt > /private/tmp/microservice-roadmap-cycle-smoke.yzqw62oQ/generation.log 2>&1

# Final external verification.
python3 /Users/asmith/.codex/skills/microservice-planning/scripts/validate_bundle.py plan-input  # exit 0
python3 /Users/asmith/.codex/skills/microservice-planning/tests/check_handoff.py plan-input status-release.md  # exit 0
python3 /Users/asmith/.codex/skills/microservice-planning/scripts/validate_bundle.py docs/microservices/planning/roadmap  # exit 0
python3 /Users/asmith/.codex/skills/microservice-planning/tests/check_handoff.py docs/microservices/planning/roadmap plan-input  # exit 0
PYTHONDONTWRITEBYTECODE=1 python3 verify_cycle.py > verification.md  # exit 0
diff -qr /private/tmp/microservice-planning.hiNObe3S/delivery/cycle-input plan-input  # exit 0
cmp /private/tmp/microservice-planning.hiNObe3S/delivery/status-release.md status-release.md  # exit 0
```

<a id="run-5"></a>

### 5. Plan from the envelope-free Indexer fixture

The installed helper recognized the envelope-free seam index. The output is a valid production v1 plan. Each gate cites an actual requirement or decision in the upstream inventory, and the input stayed envelope-free and byte-identical.

Scratch-only workspace `/private/tmp/microservice-plan-envelope-smoke.ZYekYZGz`

Scratch-only generated bundle directory `/private/tmp/microservice-plan-envelope-smoke.ZYekYZGz/docs/microservices/planning/plan`

**Scratch-only artifacts**

- Input at `/private/tmp/microservice-plan-envelope-smoke.ZYekYZGz/indexer/bundle/index.md`
- Bundle index at `/private/tmp/microservice-plan-envelope-smoke.ZYekYZGz/docs/microservices/planning/plan/index.md`
- Manifest at `/private/tmp/microservice-plan-envelope-smoke.ZYekYZGz/docs/microservices/planning/plan/bundle.json`
- Generation prompt at `/private/tmp/microservice-plan-envelope-smoke.ZYekYZGz/prompt.txt`
- Generation log at `/private/tmp/microservice-plan-envelope-smoke.ZYekYZGz/generation.log`
- Detailed verification at `/private/tmp/microservice-plan-envelope-smoke.ZYekYZGz/gate-citations.md`

```sh
# Generation exited 0.
codex exec --ignore-user-config --disable hooks --disable multi_agent -c 'web_search="disabled"' --ephemeral --skip-git-repo-check --sandbox workspace-write -C /private/tmp/microservice-plan-envelope-smoke.ZYekYZGz - < /private/tmp/microservice-plan-envelope-smoke.ZYekYZGz/prompt.txt > /private/tmp/microservice-plan-envelope-smoke.ZYekYZGz/generation.log 2>&1

# Final external verification.
python3 /Users/asmith/.codex/skills/microservice-planning/scripts/validate_bundle.py docs/microservices/planning/plan  # exit 0
python3 /Users/asmith/.codex/skills/microservice-planning/tests/check_handoff.py docs/microservices/planning/plan indexer/bundle  # exit 0
PYTHONDONTWRITEBYTECODE=1 python3 check_gate_sources.py > gate-citations.md  # exit 0
test ! -e indexer/bundle/bundle.json  # exit 0
test ! -L indexer/bundle/bundle.json  # exit 0
diff -qr /private/tmp/microservice-planning.hiNObe3S/delivery/native-envelope-free/bundle indexer/bundle  # exit 0
cmp /private/tmp/microservice-planning.hiNObe3S/delivery/native-envelope-free/application.md indexer/application.md  # exit 0
shasum -a 256 -c installed-skill.sha256  # exit 0
```

<a id="run-6"></a>

### 6. Plan from the Field Reports architecture bundle

Both manifests validated. The plan retained the Field Reports application ID and its unset environment. Every gate cites a governing requirement or decision anchor in the architecture. The source bundle and linked requirements match the originals.

Scratch-only workspace `/private/tmp/microservice-field-reports-smoke.jrDoj0VT`

Scratch-only generated bundle directory `/private/tmp/microservice-field-reports-smoke.jrDoj0VT/docs/microservices/planning/plan`

**Scratch-only artifacts**

- Input at `/private/tmp/microservice-field-reports-smoke.jrDoj0VT/field-reports/docs/microservices/architecture/greenfield-2/index.md`
- Bundle index at `/private/tmp/microservice-field-reports-smoke.jrDoj0VT/docs/microservices/planning/plan/index.md`
- Manifest at `/private/tmp/microservice-field-reports-smoke.jrDoj0VT/docs/microservices/planning/plan/bundle.json`
- Generation prompt at `/private/tmp/microservice-field-reports-smoke.jrDoj0VT/prompt.txt`
- Generation log at `/private/tmp/microservice-field-reports-smoke.jrDoj0VT/generation.log`
- Detailed verification at `/private/tmp/microservice-field-reports-smoke.jrDoj0VT/gate-citations.md`

```sh
# Generation exited 0.
codex exec --ignore-user-config --disable hooks --disable multi_agent -c 'web_search="disabled"' --ephemeral --skip-git-repo-check --sandbox workspace-write -C /private/tmp/microservice-field-reports-smoke.jrDoj0VT - < /private/tmp/microservice-field-reports-smoke.jrDoj0VT/prompt.txt > /private/tmp/microservice-field-reports-smoke.jrDoj0VT/generation.log 2>&1

# Final external verification.
python3 /Users/asmith/.codex/skills/microservice-planning/scripts/validate_bundle.py field-reports/docs/microservices/architecture/greenfield-2  # exit 0
python3 /Users/asmith/.codex/skills/microservice-planning/scripts/validate_bundle.py docs/microservices/planning/plan  # exit 0
python3 /Users/asmith/.codex/skills/microservice-planning/tests/check_handoff.py docs/microservices/planning/plan field-reports/docs/microservices/architecture/greenfield-2  # exit 0
PYTHONDONTWRITEBYTECODE=1 python3 check_gate_sources.py > gate-citations.md  # exit 0
diff -qr /private/tmp/microservice-architecture.XxJAAI/greenfield/docs/microservices/architecture/greenfield-2 field-reports/docs/microservices/architecture/greenfield-2  # exit 0
cmp /private/tmp/microservice-architecture.XxJAAI/greenfield/requirements.md field-reports/requirements.md  # exit 0
shasum -a 256 -c installed-skill.sha256  # exit 0
```

<a id="run-7"></a>

### 7. Plan from the raw tenant-status PRD

The plan lists the raw PRD as its sole input. The transition gate cites Release conditions and Status lookup. The rollback gate cites Release conditions for independent disablement and receipt validity.

Scratch-only workspace `/private/tmp/microservice-tenant-prd-smoke.rYCfm8lk`

Scratch-only generated bundle directory `/private/tmp/microservice-tenant-prd-smoke.rYCfm8lk/docs/microservices/planning/plan`

**Scratch-only artifacts**

- Input at `/private/tmp/microservice-tenant-prd-smoke.rYCfm8lk/status-release.md`
- Bundle index at `/private/tmp/microservice-tenant-prd-smoke.rYCfm8lk/docs/microservices/planning/plan/index.md`
- Manifest at `/private/tmp/microservice-tenant-prd-smoke.rYCfm8lk/docs/microservices/planning/plan/bundle.json`
- Generation prompt at `/private/tmp/microservice-tenant-prd-smoke.rYCfm8lk/prompt.txt`
- Generation log at `/private/tmp/microservice-tenant-prd-smoke.rYCfm8lk/generation.log`
- Detailed verification at `/private/tmp/microservice-tenant-prd-smoke.rYCfm8lk/gate-citations.md`

```sh
# Generation exited 0.
codex exec --ignore-user-config --disable hooks --disable multi_agent -c 'web_search="disabled"' --ephemeral --skip-git-repo-check --sandbox workspace-write -C /private/tmp/microservice-tenant-prd-smoke.rYCfm8lk - < /private/tmp/microservice-tenant-prd-smoke.rYCfm8lk/prompt.txt > /private/tmp/microservice-tenant-prd-smoke.rYCfm8lk/generation.log 2>&1

# Final external verification.
python3 /Users/asmith/.codex/skills/microservice-planning/scripts/validate_bundle.py docs/microservices/planning/plan  # exit 0
python3 /Users/asmith/.codex/skills/microservice-planning/tests/check_handoff.py docs/microservices/planning/plan status-release.md  # exit 0
PYTHONDONTWRITEBYTECODE=1 python3 check_prd_gates.py > gate-citations.md  # exit 0
cmp /private/tmp/microservice-planning.hiNObe3S/delivery/status-release.md status-release.md  # exit 0
shasum -a 256 -c installed-skill.sha256  # exit 0
```

## Inline checks from the original runs

### Initial native v1 Indexer gate and manifest assertions

This command ran from `/private/tmp/microservice-planning-smoke.hQpWoA7g` and exited `0`.

```sh
PYTHONDONTWRITEBYTECODE=1 python3 - <<'PY'
import json
from pathlib import Path
import sys

sys.path.insert(0, '/Users/asmith/.codex/skills/microservice-planning/tests')
from check_handoff import local_links, record_sections

bundle = Path('docs/microservices/planning/plan').resolve()
page = bundle / 'index.md'
source = Path('indexer/bundle/index.md').resolve()
raw = Path('indexer/application.md').resolve()
metadata = json.loads((bundle / 'bundle.json').read_text())
assert metadata == {
    'schema_version': 1,
    'kind': 'plan',
    'application_id': 'app-document-search',
    'environment': 'production',
    'inputs': ['../../../../indexer/bundle/index.md', '../../../../indexer/application.md'],
    'artifacts': ['index.md'],
}

records = record_sections(page.read_text(), {'task', 'gate'})
for node, record in records.items():
    citation = next(line for line in record.splitlines() if line.startswith('- **Sources**'))
    assert any(path in {source, raw} and fragment for path, fragment in local_links(citation, page)), node
assert (source, 'req-work-admission') in set(local_links(records['task-prove-polling'], page))
assert (page, 'task-prove-polling') in set(local_links(records['gate-core-release'], page))
assert all(phrase in records['task-prove-polling'] for phrase in
           ('heartbeat advances', 'polling resume', 'same process', 'SEARCH_INDEX_WRITE',
            'subscription', 'index store'))
print(f'PASS direct upstream record or section citations for all {len(records)} task and gate records')
print('PASS polling evidence traces to req-work-admission and is required by the production release gate')
PY
```

### Envelope-free input recognition

The command uses the absolute scratch input path and exited `0`.

```sh
PYTHONDONTWRITEBYTECODE=1 python3 - <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, '/Users/asmith/.codex/skills/microservice-planning/scripts')
from validate_bundle import is_legacy_seam_index

path = Path('/private/tmp/microservice-plan-envelope-smoke.ZYekYZGz/indexer/bundle/index.md')
assert is_legacy_seam_index(path)
print('PASS copied Indexer inventory is recognized as an envelope-free seam index.')
PY
```

## Recovered diagnostics

- The initial native-plan check used the following optional search for a gate whose ID contained polling, readiness, or admission. It exited `1` because the generated plan placed polling proof in a task and required that task through the core release gate. The follow-up verified the task-to-requirement link and release-gate dependency. Initial native plan (scratch-only) at `/private/tmp/microservice-planning-smoke.hQpWoA7g/docs/microservices/planning/plan/index.md#gate-core-release`

```sh
rg -n -A18 'id="gate-[^"]*(polling|readiness|admission)' docs/microservices/planning/plan/index.md  # exit 1
```

- The first run of `PYTHONDONTWRITEBYTECODE=1 python3 verify_roadmap.py > verification.md` in the two-plan roadmap workspace exited `1`. It counted gate links reused as prerequisites as duplicate work assignments. The final check distinguishes unique task assignments from reusable gate references and exited `0`. Final roadmap check (scratch-only) at `/private/tmp/microservice-roadmap-smoke.zG9Zy0Ig/verification.md`
- The first run of `PYTHONDONTWRITEBYTECODE=1 python3 verify_cycle.py > verification.md` in the cycle workspace exited `1`. The readiness assertion omitted the generated wording “available now.” The final check recognized that wording, verified both directed edges and the blocked tasks, and exited `0`. Final cycle check (scratch-only) at `/private/tmp/microservice-roadmap-cycle-smoke.yzqw62oQ/verification.md`
- The Field Reports generation log records an intermediate coverage assertion for the export API contract. The generation run repaired the citation and exited `0`. The final installed validator, handoff checker, and gate check all exited `0`. Field Reports generation log (scratch-only) at `/private/tmp/microservice-field-reports-smoke.jrDoj0VT/generation.log`

The consolidation revalidated all seven output manifests with the installed validator and recounted their local links. All requested smoke-test checks are complete.
