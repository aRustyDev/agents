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
`bundle`, `verified-attestation.json`, and `artifact-record.json`.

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
name that exact run and attempt, its source repository ID and URL to match,
and its source repository digest to match the producer run's `head_sha`. The
producer workflow revision and the explicitly checked-out candidate SHA are
separate identities. Failed verification clears any previous output files.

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
