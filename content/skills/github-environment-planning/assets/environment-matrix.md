# Environment planning matrix

This starter is a review artifact. Fill each selected row from the named
repository and its provider. Mark an unreadable or unavailable fact `blocked`
with the owner and dependent work. Do not record secret values. An existing
equivalent environment retains its actual name and policies.

## Repository and evidence

| Field | Observed or proposed value | Source / verifier | Status / owner |
| --- | --- | --- | --- |
| Repository and numeric ID | `<owner/repo, ID>` | `<GitHub read>` | `<status, owner>` |
| Protected default branch | `<branch>` | `<branch and ruleset read-back>` | `<status, owner>` |
| Selected capabilities and role mappings | `<roles and actual environment names>` | `<brief, existing environments>` | `<status, owner>` |
| Reader App identity and installation | `<App and installation IDs>` | `<repository-scoped installation, permissions, secret collision audit>` | `<status, owner>` |
| Provider identity policy | `<issuer, audience, repo, workflow, environment, target>` | `<provider policy and verification>` | `<status, owner>` |
| Required-check inventory | `<check names and producers>` | `<branch rules and rulesets>` | `<status, owner>` |

## Release trust and writer decisions

Complete this section with the target maintainer when release is selected.
Record nonsecret identities, categories and evidence only. Mark unknown or
unverified items blocked with an owner and the next verification; a trust
decision is not evidence that GitHub or an external authority enforces it.

| Decision or evidence | Selected arrangement / coverage | Source / reviewer and verification | Status / owner / next step |
| --- | --- | --- | --- |
| Trusted repository owner, administrators and break-glass | `<participants and trust boundary>` | `<maintainer decision and independent review>` | `<status, owner>` |
| Writer and credential categories | `<Apps, OAuth, tokens, keys, collaborators, workflows, platform and external actors>` | `<reviewed or unknown per category; no secret values>` | `<status, owner>` |
| Authorization and token-lifecycle authority | `<provider, administrator, writer routing and protected state>` | `<effective permissions, exclusions and custody>` | `<status, owner>` |
| Recovery and request drainage | `<recovery owner, evidence and process>` | `<session and in-flight request verification>` | `<status, owner>` |
| Exact-attempt admission and preflight reader quarantine | `<selected controls and accountable owners>` | `<independent enforcement and race tests>` | `<status, owner>` |

## Roles

| Role / actual environment | Trusted caller, event, workflow run ref | Eligible source and artifact evidence | Target and provider identity | Permissions | Reviewers, self-review, ref and other protections | Concurrency | Repo opt-in and activation proof | Status, owner, blockers |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Preview / `<actual>` | Trusted default-branch controller; eligible PR | Current verified PR revision and per-attempt artifact | Explicit isolated preview target; preview-only identity | `<minimum>` | `<verified policy>` | `<per target>` | `REPO_INIT_PREVIEW_ENABLED` / `<read-back>` | `<status, owner>` |
| Dev / `<actual>` | Trusted default-branch controller | Eligible default-branch SHA and per-attempt artifact | `<dev target and dev-only identity>` | `<minimum>` | `<verified policy>` | `<target>` | `REPO_INIT_DEV_ENABLED` / `<read-back>` | `<status, owner>` |
| Stage / `<actual>` | Trusted default-branch controller | Current eligible release PR head, then reviewed exact squash-merge SHA and stable assets | `<stage target and stage-only identity>` | `<minimum>` | `<verified policy>` | `deploy-stage`, queued, no cancellation, held through evidence | `REPO_INIT_STAGE_ENABLED` / `<read-back>` | `<status, owner>` |
| Prod / `<actual>` | Authorized default-branch controller after trusted publisher | Protected stable tag, exact source, published immutable release and verified asset inventory | `<prod target and controller-bound identity>` | `<minimum>` | Exact default-branch branch policy, no tag or extra ref, `<reviewer policy>` | `<production target>` | `REPO_INIT_PROD_ENABLED` / `<read-back>` | `<status, owner>` |
| Release / `<actual>` | Dedicated approved default-branch workflow per operation | Bootstrap, RC or stable operation evidence per policy | Release App identity and separately enforced protection App | `<minimum per App/job>` | Independent, non-bypassable protection rule; `<verified policy>` | `<release operation>` | `<repository flag and read-back>` | `<status, owner>` |

## Variables and secret names

| Name | Type / scope | Consuming job | Provisioning and rotation owner | Verification / collision audit | Status |
| --- | --- | --- | --- | --- | --- |
| `REPO_INIT_PREFLIGHT_APP_ID` | Variable / repository | Selected preflight and worker | `<owner>` | `<scope and App identity>` | `<status>` |
| `REPO_INIT_PREFLIGHT_APP_PRIVATE_KEY` | Secret / repository | Selected preflight and worker | `<owner>` | `<repo, org and environment name collision check>` | `<status>` |
| `RELEASE_APP_PRIVATE_KEY` | Secret / release environment | Approved release key-bearing job | `<owner>` | `<independent policy and scope check>` | `<status>` |
| `<role activation variable>` | Variable / repository | Read-only metadata App | `<owner>` | `<repository API exact true and access>` | `<status>` |
| `<provider target or secret name>` | `<type and scope>` | `<job>` | `<owner>` | `<scope and identity>` | `<status>` |

## Contribution and handoffs

| Capability / owner / template and variant | Input and origin | Asset / destination and scoped current → proposed value | Status | Prerequisites, required access, and dependent work | Verification command / cwd |
| --- | --- | --- | --- | --- | --- |
| `github-environment-planning` / `<owner>` / `environment-matrix` / `<variant>` | `<brief and evidence>` | `assets/environment-matrix.md` / `<selected destination or review only>` | `<create/reuse/edit/blocked>` | `<owner and blockers>` | `<command / cwd>` |
| Workflow planning | `<approved role and evidence contract>` | `<caller and preflight handoff>` | `<status>` | `<unavailable adapter or evidence>` | `<command / cwd>` |
| Repository configuration | `<environment, rule, variable and permission settings>` | `<named repository settings>` | `<status>` | `<access and approved apply>` | `<API read-back / cwd>` |
| CI testing | `<stage endpoint and serving-revision method>` | `<integration handoff>` | `<status>` | `<target owner>` | `<command / cwd>` |
| Release flow | `<release operation, stage receipts, stable assets>` | `<publication handoff>` | `<status>` | `<policy and release owner>` | `<command / cwd>` |

## Per-attempt artifact record

| Field | Verified value / source |
| --- | --- |
| Named repository and numeric ID | `<repo, ID>` |
| Trusted producer workflow and approved signer revision | `<workflow, revision>` |
| Successful producer run ID and attempt | `<run, attempt, attempt API result>` |
| Verified source SHA and eligible source type | `<SHA, candidate head or squash>` |
| Artifact ID and archive SHA-256 | `<ID, digest>` |
| Signed predicate, attestation type and signer | `<identity, predicate, verification>` |
| Bundle path and attestation subject SHA-256 | `<path, digest>` |
| Canonical stable asset inventory digest when applicable | `<digest>` |
| Consumer run, attempt, target and verification | `<consumer, proof>` |
