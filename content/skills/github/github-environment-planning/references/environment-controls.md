# Environment planning controls

Use the [approved environment plan](https://github.com/aRustyDev/agents/issues/845#issuecomment-7245993340),
[shared contribution contract](https://github.com/aRustyDev/agents/issues/859#issuecomment-7234750389),
and [workflow handoff](https://github.com/aRustyDev/agents/issues/842#issuecomment-7235413660).
The matrix is a proposal and evidence inventory. Workflow planning owns
workflow wiring, repository configuration owns remote settings, CI testing owns
serving-revision assertions, and release flow owns release eligibility and
publication. Record every unavailable owner handoff as a blocker.

## Inventory and reconciliation

Resolve an existing target repository by name and numeric ID. For a repository
not yet created, record its proposed name and creation owner, mark the ID
pending and continue planning; block remote environment settings and activation
until the ID is read back. Inventory its protected
default branch, environments and their protections, workflow run refs and
identities, deployment targets, access and visibility limits, required checks,
existing provider trust, reader and release App installations, and variable and
secret **names** at repository, organization and environment scope. Record
sources and the access needed for read-back. Reuse a single compatible existing
environment and preserve its name, for example role `stage` using `staging`.
Present proposed policy changes and current values; block ambiguous mappings,
unreadable protections, unavailable reviewers, incompatible identity, an
unprovisioned preview or reserved-secret collisions with an owner and a reason.
The configuration owner alone applies approved changes for the named repo and
verifies the resulting effective settings. Resolve matching identifiers rather
than duplicating entries. Preserve custom and handwritten content and verify an
identical second preview is empty.

### Release trust and writer decisions

For a selected release role, inspect available authorized sources first, then
ask the target maintainer for missing or ambiguous decisions; reuse decisions
already confirmed in the session. Identify the trusted repository owner,
administrators and break-glass participants; the authority that orders
authorization changes and token lifecycle; its administrator, recovery owner
and independent verifier; and
how each permitted writer routes changes through that authority. Do not assume
an owner assertion excludes out-of-band writes or that distinct roles prove
independent administration. The maintainer selects the provider and trust boundary; do not
assume the skill author's account, App or infrastructure is available.

Review the relevant writer categories with the maintainer: installed and
authorized Apps, OAuth grants, personal tokens, SSH and deploy keys,
collaborators, workflows and their credentials, platform actors and external
automation, plus administrators able to change repository and environment
protections or the chosen authority. For an external authority include its
effective administrative access, inherited policies and sessions. Record only
nonsecret identities or categories, the source and reviewer, and whether each
is reviewed or unknown. Never request or record credential values. A reviewed
empty category is different from an unavailable or unknown category.

Use the [local matrix](../assets/environment-matrix.md) writer rows to inventory every
actor class, including administrator and break-glass powers, and the effective
identity and scope through which each can act. For each actor or category
consider effects on tags, release PRs, drafts, release assets and publication,
including direct creation or modification of a draft or assets and publishing a
release using an existing tag. Record the actual control, explicit residual
trust, evidence source and review date, unknowns, responsible owner and next
qualification step. Record independently qualified controls separately from
maintainer assertions. Mark a category reviewed empty only after an authorized
review establishes it has no actors; an unavailable inventory is unknown, not
empty or independently qualified. Assess inherited authority and active sessions
as well as direct grants. Never infer production review from release selection.

Inventory and admission, session-drainage and recovery evidence collection are
defensive, read-only planning. Do not change remote permissions or settings in
this skill. Propose a scoped handoff to the configuration owner. Qualification
requires independent evidence of enforcement for the selected scope. Local
mocks, sampled checks, signed assertions and successful callbacks provide only
the observations they record.

In the matrix distinguish the maintainer's selected trust assumptions from
evidence independently establishing the control, writer exclusion, session and
request drainage, recovery and exact-attempt admission. Link each unverified
item to its owner and next verification. Unavailable inventory, a missing
authority, an unqualified fence or ambiguous recovery keeps release activation
blocked; documenting a choice, signed assertion or local lock is not proof of
enforcement. Other independently usable planning work can continue.

## Role policies and activation

All discovery, build, runner-local smoke tests and dry runs run without an
`environment` and without deployment credentials. This prevents a first run
from implicitly creating an unprotected GitHub environment. The matrix records
prerequisites and owners, not secrets. New setup adds no required checks and
preserves existing protections. Real deploy and release-key jobs default to
disabled until the maintainer selects apply and the settings owner verifies
provisioning and protections.

Use a trusted default-branch controller for every real role. The controller
re-resolves requests and does not treat dispatch inputs, caller-provided files,
job names, or a latest artifact as authorization.

- **Preview:** resolve an eligible PR's current exact revision and an explicitly
  provisioned isolated target using the preview-only identity. Record expiry,
  cleanup ownership and per-target concurrency. Fork PRs run local checks and
  dry runs unless an independently verified preview path is approved.
- **Dev:** resolve an eligible default-branch SHA and its verified artifact.
  Record the dev-only target, identity and chosen reviewer policy.
- **Stage:** require the eligible signed release PR's exact current head for a
  candidate build. Separately require the reviewed PR's exact squash-merge SHA
  and its stable assets after merge. A synthetic PR merge SHA cannot substitute
  for either. Candidate and squash integrations use one repository-scoped
  `deploy-stage` concurrency group with `queue: max` and no cancellation,
  holding it through deploy, integration, serving-revision proof and evidence
  recording. Re-resolve eligibility and evidence after approval and queueing and
  immediately before writing. The release owner independently confirms that
  the recorded stage workflow, run attempt and job completed successfully.
- **Prod:** the trusted controller resolves an authorized successful stable
  publisher, exact protected stable tag and commit, published immutable release,
  and matching stable asset inventory. The GitHub environment permits the exact
  default branch as a branch rule with no tag or extra ref rules. Bind provider
  credentials to the authorized workflow, repository, environment, target and
  audience using claims the provider actually enforces. If the selected provider
  cannot enforce this boundary, block activation until an equivalent
  independent control is verified. A tag identifies a payload and does not
  authorize a tag-ref workflow to enter production.
- **Release:** keep `RELEASE_APP_PRIVATE_KEY` only in the release environment.
  Use an independent protection App separate from the release App, with bypass
  disabled. Verify the independent rule, its enabled state, workflow mapping
  and effective protections before enabling key-bearing jobs. The release App
  performs authorized writes; the policy App uses deployment approval and only
  the additional read access needed for verification.

A repo-scoped metadata App provides read-only preflight access. Its installation
is limited to the named repository, Variables read and mandatory Metadata read.
Use a separately reviewed reader for other necessary access; the token action
can inherit the App installation's permissions. Reserve
`REPO_INIT_PREFLIGHT_APP_PRIVATE_KEY` for its repository-scoped key and verify
that organization, repository and environment scopes cannot shadow it. Record
`REPO_INIT_PREFLIGHT_APP_ID`, key ownership and rotations. Mint a short-lived
reader token before entering an environment and mint a fresh token in the
worker after approval and queueing. Read the named repository's variable via
`GET /repos/{owner}/{repo}/actions/variables/{name}` and require its exact value
`true`. Missing, malformed, false or unreadable values block entry. Organization
or environment variables and the merged `vars` context do not prove that the
repository flag is set. Re-read with the fresh token before credential use or
the first target write, and before recording evidence when applicable. A
revoked flag or unreadable state blocks the write. The independent release
protection rule also verifies the live flag before approval. These reads do
not prevent an authorization change between a check and a write; independently
enforced authorization-change controls remain required.

## Release-key protection rule

The policy App must verify GitHub's signed protection request, resolve the
repository, deployment, workflow ID and path, event, ref, run ID, attempt and
key-bearing job through GitHub, and map the exact trusted workflow identity to one
operation from its approved allowlist. It must re-read the pending deployment,
run attempt and environment immediately before its approval callback. The
allowlist maps one key-bearing job per run and three dedicated workflow
identities to these operations:

1. **Bootstrap or refresh:** a designated protected default-branch push may
   open the first App-authored signed release PR without an existing PR or tag.
   Resolve the configured App installation, intended branch and base. A refresh
   verifies the existing PR's App identity, repository and refs. Ambiguity or
   conflict blocks the write.
2. **RC update:** a trusted default-branch `workflow_run` controller consumes a
   successful read-only PR observer. Resolve its identity and event, base and
   head repositories and refs, configured App, signatures and current PR head.
   Reject forks, stale heads, wrong origins and ambiguous PRs. Recheck the head
   after a wait and before updating the rolling tag or unpublished draft.
3. **Stable publication:** a protected default-branch push resolves the
   reviewed merged App PR and its exact squash SHA. Require successful trusted
   stage evidence for the final PR head and for the exact squash SHA and stable
   asset digests, verified tag protection and release immutability. The release
   owner alone decides publication and retry behavior. Failure, cancellation,
   missing, stale, or conflicting evidence blocks key access and tag creation.

Derive the operation from the allowlist, never from requester-supplied job names
or dispatch parameters. A missing, bypassable, unsupported or unreadable rule,
flag, workflow identity, operation evidence or deployment blocks approval and
activation. Demonstrate that an unrelated default-branch workflow and a listed
workflow missing required evidence cannot obtain the release key.

## Artifact and stage handoffs

The producer supplies repository and trusted workflow identity, successful run
ID **and attempt**, verified checkout SHA, artifact ID, archive SHA-256 and the
bundle's attestation subject digest. A trusted signing job in the same producer
run verifies the authorized build and upload for that attempt, then attests the
bundle using a pinned `actions/attest` with a custom predicate binding the
repository, producer workflow, run and attempt, source SHA, artifact ID and
archive digest. Give only the signing job `attestations: write` and
`id-token: write`; candidate code executes separately from signing and release
credentials.

The consumer verifies the expected producer workflow, repository, successful
specific run attempt, approved signer revision and predicate type. It verifies
the signed predicate's identity and archive digest against the selected
artifact, and independently verifies the attestation subject against bundle
bytes. The artifact API's run association alone does not establish attempt
provenance. Wrong or missing signer, source, run, attempt, artifact ID, archive
or bundle digest blocks the handoff, even for identical bytes from an earlier
attempt. Stable publication additionally compares the actual individual assets
with the approved post-merge stage inventory. Distinguish producer identity
from the consuming stage run and attempt.

Workflow planning's stage authorization handoff uses the fields documented in
its stage wrapper: repository ID, PR number, candidate or squash mode, source
SHA, artifact ID, archive digest, producer workflow/run/attempt, target,
attestation digest, bundle path and subject digest, and inventory digest. The
trusted authorization adapter must derive those values from independently
verified evidence and output them only after all checks pass. A JSON claim or
request ID is not proof. The deployment wrapper similarly requires trusted
role-specific verification and passes an authenticated identity and exact bundle
to the deployment owner. For prod the payload is resolved from verified
immutable release assets. Unavailable environment, release, identity or testing
adapters remain explicit prerequisites; describing their interfaces does not
make the handoff deployable.

## Verification scenarios

Plan three independent release qualification handoffs with the target
maintainer. Use synthetic evidence and the designated disposable fixture during
its assigned test window. The human operator owns GitHub writes.

- **Exact-attempt admission.** The protection owner verifies that only the
  intended run, attempt, deployment and job can receive the canary across
  cancellation, reruns and delayed, duplicate or uncertain callbacks. A prior
  callback returned HTTP 204 and the newer attempt ran in a [disposable
  fixture](https://github.com/aRustyDev/issue-868-protection-fixture/actions/runs/46232603783).
  Use that observation to record the unresolved binding requirement.
- **Competing-writer exclusion.** The authorization owner verifies allowed and
  denied principals across direct ref, draft, asset and publication operations.
  Include releases against an existing tag and administrator or delegated
  policy changes while authorization is pending.
- **Recovery and drainage.** The recovery owner verifies that uncertain
  callbacks, old grants, active sessions and in-flight requests are settled
  before reopening. Require independent continuity evidence after restart or
  restore and confirm that a prior request cannot authorize a new write.

Run skill and matrix validation and verify standalone and guided contributions
are equivalent. In greenfield and existing fixtures, ensure dry runs leave
required checks and remote environment inventory unchanged, an equivalent
`staging` name is reused, and a second preview is empty. Use a supported
disposable GitHub repository, test Apps and provider target for controls that
cannot be established locally. Capture run and attempt links, authoritative
read-backs, observed credential grants, target writes and verification results.

Exercise repository opt-in `true`, `false`, absent, unreadable, and
organization-only and environment-only values. Revoke opt-in after queueing or
approval and show no credential use or target write. Attempt an unrelated
release-key workflow and a listed workflow missing operation evidence; both are
denied independently. Verify an eligible first bootstrap, stale or wrong-origin
RC rejection, stage on the candidate head and separately on the squash SHA,
and failed squash integration leaving the stable tag absent. Test identical
bundle bytes across two attempts, wrong signer, unsigned records, wrong artifact
ID, archive digest and subject digest, synthetic-merge source, a superseded
candidate and a missing preview target. Verify the exact successful attempt and
matching evidence alone authorizes the artifact. Finally verify prod accepts the
authorized default-branch controller and immutable published release while an
RC-tag workflow and unrelated workflow obtain neither credentials nor writes.
