# Environment verification scripts

Copy `repo-opt-in.py` into `.github/scripts/repo-init-env/` in a selected target
repository. The workflow-planning deployment examples call it with `--role`
for each preflight and again after approval and queueing. The caller must mint
an installation token for the dedicated repository-scoped read-only metadata App
and supply it in `GH_TOKEN`. The reader uses the runner's repository name and
numeric ID, reads that repository's variable API directly, and requires the
exact string `true`. It does not establish the token's App identity, access
scope, environment protections, or deployment eligibility. This version
supports GitHub.com only and blocks other API hosts.

`verify-artifact.py` verifies one uploaded deploy bundle. Invoke it from trusted
controller code, with `GH_TOKEN` and a trusted `gh` CLI. Its required options
are `--repo`, `--repository-id`, `--run`, `--attempt`, `--artifact`,
`--workflow-id`, `--source-sha`, `--signer-workflow`, `--signer-digest`,
`--predicate-type`, `--bundle-path`, and `--output-dir`. The output directory
must already exist and be private to this invocation. On success it contains
`bundle`, `verified-attestation.json`, `attestation-identity.json`, and
`artifact-record.json`.
For a `pull_request` producer, `--pull-request` must be the independently
authorized positive decimal PR number. For a `workflow_dispatch` producer,
`--producer-ref` must be an independently reviewed full branch ref such as
`refs/heads/main`; tags and unreviewed refs are unsupported. `push`,
`pull_request`, and branch `workflow_dispatch` producers are supported;
`workflow_run` and other events fail closed until their provenance semantics
are independently qualified.
The verifier requires GitHub CLI 2.102.0 or newer, which fixes the
[signer-workflow prefix matching advisory](https://github.com/cli/cli/security/advisories/GHSA-wjmr-j3rp-mh2g).
The version check does not authenticate the executable; the controller owner
must install and independently verify a reviewed CLI build.

Derive the expected repository, producer run and attempt, workflow ID, source
SHA, artifact ID, signer workflow, pinned signer revision and predicate type
from the separately reviewed release/environment policy and live eligibility
checks. A workflow-dispatch input or unsigned JSON is not a trust anchor. The
script checks the repository ID, successful producer attempt and artifact
association, GitHub's archive digest, and `gh attestation verify` with a pinned
signer workflow and revision. The signed custom predicate must contain string
fields `repository`, `repository_id`, `producer_workflow_id`, `producer_run_id`,
`producer_attempt`, `source_sha`, `artifact_id`, and `archive_sha256`. The
verified subject is the bundle inside that archive; its SHA-256 is recorded
separately from the archive digest.

The verifier also requires the verified certificate's run invocation URL to
name that exact run and attempt, and its source repository ID and URL to match.
For `push`, its source repository digest must match the producer run's
`head_sha`. For `workflow_dispatch`, the digest must match the run's `head_sha`,
the run's `head_branch` must match the reviewed branch ref, and the verified
certificate must identify `workflow_dispatch` and that exact branch ref. A
public synthetic non-default-branch dispatch fixture demonstrated those
identities for one run; it does not qualify all producer workflows or branch
administration. For `pull_request`, it must match GitHub's current test merge
commit, independently read from the open, mergeable authorized PR and its
merge ref. The run must have exactly one matching PR association, and its head
and base snapshot must match the current PR and the merge commit's two parents.
The verifier repeats the attempt and PR reads before publishing results.
Superseded, closed, ambiguous or unavailable PRs are unsupported and fail
closed. The producer workflow revision and the explicitly checked-out candidate
SHA are separate identities. Failed verification clears previous output files.

These repeated reads do not make GitHub state atomic or prove that it cannot
change immediately after verification. The caller must use independently
qualified authorization-change controls and revalidate before target writes.
The verification binds the current GitHub merge identity; it is not a
historical proof of a prior PR state and does not establish which checkout the
producer actually used.

The verifier requires one matching entry among those returned by the GitHub
CLI. The CLI fetches at most 30 attestations by default, so this does not prove
there are no other matches outside its returned set. Global uniqueness, if
required by the owner, needs independently complete enumeration and review;
raising the CLI limit alone does not prove completeness.

The signer must be a qualified trusted workflow whose execution and predicate
construction cannot be controlled by candidate code. A verified predicate is
still a claim by that signer, not independent proof of release eligibility.
The release and environment owners must resolve current head or squash SHA,
verify required protections, target and provider identity, authorize production
release assets, and perform the final read-back before any target write. This
script supplies artifact evidence only and never authorizes a deployment.
Unsupported attestations, missing trust anchors, absent producer controls,
inaccessible data, and any mismatch block the handoff. Mocked tests do not
qualify a real signing or production deployment path.

## Stage artifact handoff

`verify-stage-artifact.py` is a fail-closed bridge between a separately
authorized stage identity and the artifact verifier above. The stage workflow
starter invokes it in preflight, after queueing and immediately before the first
target write; the owner must install the scripts and reviewed policy. A trusted
controller must independently authorize the current PR or squash revision,
target, environment, and protections. The authorized record must be generated
from those live checks; an untrusted workflow input or request is not authority.
The bridge checks the verifier's record, bundle bytes, and attestation output
against that record. It does not validate the deployment target, stage receipt,
asset inventory, authorization-change control, or admission fence.

Copy both verifier scripts to `.github/scripts/repo-init-env/`. The owner must
place a reviewed JSON policy on the protected controller checkout with exactly
these fields: `version` (integer `1`), `repository`, `repository_id`,
`producer_workflow` (the `.github/workflows/...` path),
`producer_workflow_id` (positive decimal string), `signer_workflow` (the
repository-qualified workflow path), `signer_digest` (40 lowercase hex
characters), `predicate_type`, and `bundle_path`. All values except `version`
are strings. For a branch `workflow_dispatch` producer, the policy must also
contain `producer_ref`, the independently reviewed full branch ref. It must not
be taken from an untrusted request or from the run being verified. The workflow
path and numeric workflow ID must be reviewed as a
pair; neither a webhook, request, nor unsigned authorization record can choose
these pins. The authorized producer workflow ID and path must both match the
reviewed policy. The stage workflow uses the dedicated metadata App token only
for repository opt-in reads. Its separately scoped job token needs read access
to Actions runs and artifacts, repository contents, pull requests for PR
producers, and attestations for private repositories. The template requests
those job permissions; the actual installation, token scope, and private
attestation path must be independently qualified. GitHub requires Enterprise
Cloud for attestations in private repositories. The authorization adapter must
independently obtain and verify current opt-in through a qualified source or
credential; the separately executed reader does not supply that authority or
make the overall check atomic.
An authorization for a PR producer must include `pull_request` as an
independently authorized positive decimal string; the bridge passes this to
the artifact verifier. Do not derive it from the producer's untrusted input.

After obtaining the owner authorization, invoke:

```sh
python3 .github/scripts/repo-init-env/verify-stage-artifact.py \
  --policy .github/repo-init-stage/artifact-policy.json \
  --authorization "$RUNNER_TEMP/stage-authorization.json" \
  --repository "$GITHUB_REPOSITORY" --repository-id "$GITHUB_REPOSITORY_ID"
```

The authorized `attestation_digest` must equal `digest` from a trusted
verification's `attestation-identity.json`, whose `scheme` is
`dsse-cert-sha256-v1`. This identity is derived only after `gh` verifies the
selected attestation and the script checks its repository, workflow, attempt,
subject, and signed predicate. The identity hashes the ASCII domain
`repo-init-attestation-dsse-cert-v1` followed by a zero byte, then the payload
type, decoded DSSE payload, decoded signature, and DER signing certificate, in
that order. Each component is preceded by its unsigned eight-byte big-endian
length. The current implementation accepts only Sigstore v0.3 bundles with
one signature, a single leaf certificate, and an in-toto JSON payload matching
the CLI's verified statement. Other forms fail closed. The identity excludes
transparency-log proofs, timestamps, retrieval URLs and other verification
material: `gh` must independently verify the complete bundle on each call.
This digest identifies signed material, not an exact transparency bundle; it is
not itself a signature or independent signer-job proof.

This scheme replaces the earlier hash of all `verified-attestation.json` bytes;
old authorizations must be reissued after trusted verification and are not
accepted through a legacy fallback. The owner must adopt and independently
qualify this versioned identity and the reviewed CLI and verifier builds before
relying on it. The signed source field remains a producer assertion.

Run the bridge in preflight and again after approval and queueing, before the
first target write, with freshly verified live authorization each time. A caller
must also compare the exact downloaded archive and deployed bundle to the
authorized digests immediately before use, and recheck mutable eligibility. The
current mock-based tests exercise this wiring and mismatch handling only; they
do not establish real GitHub signer provenance or close any authorization race.
