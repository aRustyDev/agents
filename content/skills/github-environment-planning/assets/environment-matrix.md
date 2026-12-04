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
| Authorization and token-lifecycle authority | `<provider, administrator, writer routing and protected state>` | `<effective permissions, exclusions and custody>` | `<status, owner>` |
| Recovery and request drainage | `<recovery owner, evidence and process>` | `<session and in-flight request verification>` | `<status, owner>` |
| Exact-attempt admission and preflight reader quarantine | `<selected controls and accountable owners>` | `<independent enforcement and race tests>` | `<status, owner>` |

## Release writer coverage and qualification

Use one row per effective identity and affected input or operation; expand a
category into separate rows when scope, enforcement, or owner differs. These
are prompts, not claims about the repository. Inventory alone does not prove a
writer is excluded or that a control works. Record `unknown` when discovery or
verification is incomplete; record `reviewed-empty` only with the discovery
scope, evidence, reviewer and date. Record accepted trust assumptions in the
decision column. Mark a control `independently qualified` only when independent
evidence establishes enforcement for that operation and scope. Record what
would invalidate the evidence. Use nonsecret evidence and omit credential values.

| Writer category / identity | Affected input or operation | Effective identity / scope | Enforcement or explicit trust decision | Evidence / reviewer / date | Unknowns, next qualification / accountable owner |
| --- | --- | --- | --- | --- | --- |
| GitHub human users and teams | `<refs, workflow/config, releases, assets>` | `<membership, inherited access, bypass>` | `<control or trust decision>` | `<inventory and review date>` | `<unknowns, next step, owner>` |
| Release App | `<ref, draft, asset, publication writes>` | `<installation, permissions, key custody>` | `<independent protection and job boundary>` | `<read-back and review date>` | `<unknowns, next step, owner>` |
| Protection App | `<admission decisions and protection state>` | `<installation and permissions>` | `<independence, bypass and trust decision>` | `<configuration and review date>` | `<unknowns, next step, owner>` |
| Metadata App | `<opt-in and repository metadata reads>` | `<installation and permissions>` | `<repository-scoped read-only boundary>` | `<permissions and review date>` | `<additional grants, verify fixture scope, owner>` |
| Preflight reader App | `<preflight evidence and inputs>` | `<installation and permissions>` | `<quarantine and independence>` | `<permissions and review date>` | `<unknowns, next step, owner>` |
| Opt-in writer App | `<activation variable or other opt-in state>` | `<installation and permissions>` | `<authorization and trust decision>` | `<permissions and review date>` | `<unknowns, next step, owner>` |
| Third-party Apps and OAuth integrations | `<refs, configuration, releases and assets>` | `<installations, grants and scope>` | `<exclusion, enforcement or trust decision>` | `<inventory and review date>` | `<unknowns, next step, owner>` |
| Account and service credentials | `<refs, direct API writes, secrets and configuration>` | `<PATs, OAuth grants, personal SSH and deploy keys, machine accounts and service credentials>` | `<allowed paths, custody, revocation or residual trust>` | `<authorized inventories, effective grants and date>` | `<unseen grants or sessions, verify each credential class, owner>` |
| GitHub administrators and break-glass | `<rules, bypass, environments, credentials and writes>` | `<organization and repository authority>` | `<enforcement or explicit trust decision>` | `<access review and date>` | `<unknowns, next step, owner>` |
| Automation, runners, bots and external CI | `<workflow inputs, checks, artifacts, receipts and release writes>` | `<workflow, reusable workflow and action revisions, job tokens, provider and runner identity>` | `<pinning, runner isolation, signing and publishing boundaries>` | `<effective grants, runner policy, provenance and date>` | `<transitive code or triggers, verify job and signer isolation, owner>` |
| GitHub and platform actors | `<platform operations and protected state>` | `<effective authority and boundary>` | `<platform assumption or explicit trust decision>` | `<source, reviewer and date>` | `<unknowns, next step, owner>` |
| External authority, signing and recovery administrators | `<provider policy, signing, authorization and recovery>` | `<administrative identity and scope>` | `<independence, custody or trust decision>` | `<policy and review date>` | `<unknowns, next step, owner>` |

For every affected ref and release operation, link each writer to its specific
enforcement or trust decision. Cover direct draft creation and edits, asset
upload, replacement and deletion, and publication against an existing tag.
Keep these separate evidence records, with owner, review date, unknowns and next
qualification for each:

| Evidence obligation | Scope / evidence to collect | Status, unknowns, next step / owner |
| --- | --- | --- |
| Exact-attempt admission | `<operation, run and attempt, source and artifact identity; independent decision and race tests>` | `<status, unknowns, next step, owner>` |
| Writer exclusion | `<all competing identities and paths for each ref, draft, asset and publication operation; effective permissions and bypass tests>` | `<status, unknowns, next step, owner>` |
| Recovery and drainage | `<recovery authority, revoked credentials, active sessions and in-flight requests; evidence of drainage before resuming>` | `<status, unknowns, next step, owner>` |

Access to `RELEASE_APP_PRIVATE_KEY` in the GitHub release environment is
`blocked` until exact-attempt admission, competing-writer exclusion, and
recovery and request drainage each have independent qualification evidence.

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
| `RELEASE_APP_PRIVATE_KEY` | Secret / release environment | Approved release key-bearing job | `<owner>` | `<independent policy and scope check>` | `blocked` until independently qualified |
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
