# Stage integration example

This template is a handoff to the environment and release owners. A real stage
job must run protected controller code from the default-branch commit that
started it. Copy `.github/scripts/repo-init-stage.py` and the workflow to the
same destinations in the target repository. Install the reviewed adapters below
from the environment, testing, and release owners before selecting stage. The
workflow's preflight fails when those adapters are absent, before any job can
enter the stage environment. Do not treat this example as evidence that an
environment, protection, signing key, identity, or deployment target exists.
Copy the environment-planning skill's `assets/scripts/repo-opt-in.py` to
`.github/scripts/repo-init-env/repo-opt-in.py`; see that skill's script guide
for the reader App and other prerequisites. The pinned token action issues a
token with the App installation's permissions and does not expose a Variables
permission input. Independently verify that the dedicated App installation is
restricted to this repository, Variables read, and mandatory metadata read;
otherwise the reader token may carry additional permissions. Separate opt-in
steps supply that token only to the reader. This limits step environments; it
is not isolation from malicious code on the same runner. Artifact verification,
download, and owner adapters use the separately scoped job token. Private artifact
and attestation access with these permissions still requires live qualification.
Also copy `verify-artifact.py` and `verify-stage-artifact.py` from that skill to
the same script directory. The owner must supply a separately reviewed
`.github/repo-init-stage/artifact-policy.json` with the repository, producer
workflow ID and path, signer workflow and revision, predicate type and bundle
path pins described in the script guide. Missing scripts or policy stop preflight.
The workflow checks the controller checkout before using its code and after
each owner adapter returns. A lasting change to `HEAD`, or a staged or unstaged
tracked-file difference reported by Git, blocks the next adapter or a successful
job. These checks do not detect untracked or ignored files, transient changes,
or changes concealed by Git index flags or configuration. A change detected
after deployment cannot undo the target write; a change detected after recording
cannot retract the receipt.
The owner adapters and their code remain trusted.

The `request_id` is an untrusted lookup key, never authority. The authorization
adapter at `.github/repo-init-stage/authorize` receives a file containing that
key. On every invocation it must independently obtain and verify current
repository opt-in through a qualified source or credential, and verify the
exact named repository, protected controller identity and event, stage
environment and all required protections, authorized target and scoped deploy
identity, and the eligible release PR and source revision. A candidate must be
the current exact head of the eligible App-authored PR, with validated refs,
signatures and issuance receipt. A squash request must resolve the reviewed
PR's exact squash commit from the eligible default-branch push, prove branch
ancestry and review, and verify the final-head candidate-stage receipt. For
both, verify the trusted producer workflow and successful run and attempt,
artifact ID, signed producer attestation, archive digest, bundle subject digest, and canonical
asset inventory. A normal PR synthetic merge SHA cannot authorize candidate
stage. Missing, ambiguous, stale, revoked, unreadable, or mismatched facts must
return nonzero and no authorization. In particular, do not merely trust data
in the request, an unsigned JSON document, a name, or a latest-run lookup.
These checks belong to #868 and #872 and require their qualified independent
metadata and protection controls. The adapter receives the job token, which
is not the metadata App token and need not be able to read repository variables.
The owner must provide the authorizer a separately qualified current-state
source or credential; the workflow reader's separate opt-in steps neither
supply that source nor make authorization atomic. The adapter must also require
that the protected deploy, integrate, verify-serving and record-evidence
adapters exist and have been reviewed and bound to the stage-only identity.

On success the adapter writes only a JSON object to stdout. Its provisional
identity contract must be adopted and independently verified by the #872 owner
before activation. It contains `authorized: true` and
`identity_schema: "repo-init-stage/v2"`, plus these nonempty strings:
`repository_id`, `pull_request`, `mode` (`candidate` or `squash`),
`base_repository_id`, `head_repository_id`, `base_ref`, `head_ref`,
`final_head_sha`, `release_version`, `source_sha`, `artifact_id`,
`archive_sha256`, `producer_workflow`, `producer_workflow_id`,
`producer_job_id`, `producer_check_run_id`, `producer_run_id`,
`producer_attempt`, `producer_run_sha`, `producer_workflow_sha`,
`release_notes_digest`, `target`,
`bundle_path`, `bundle_sha256`, `attestation_digest`, and `inventory_digest`.
Both repository IDs must equal the authorized repository; refs are full
`refs/heads/...` values. The version is a stable `vMAJOR.MINOR.PATCH` and
the candidate source must equal final head H. For squash, `source_sha` is
S and the object also requires `triggering_push_run_id`,
`triggering_push_attempt`, `triggering_push_before_sha`,
`triggering_push_sha` (the push's after SHA).
The owner must verify the protected-branch push's exact run and attempt, its
before/after commits and ancestry, S, reviewed H, and notes from authoritative
owner-controlled evidence. Both modes bind the independently reviewed notes
digest. A notes, producer job, producer run revision, or producer workflow
revision change between preflight, queueing, target write, and receipt recording
stops the affected path. The v2 schema deliberately rejects old v1 adapter
responses; owners must migrate and requalify their adapters before activation.
The producer run SHA and workflow SHA are separately verified historical
identities and need not equal each other or the deployed source H or S.

`release_packages` is a sorted, unique array of 1–1000 selected package
identifiers. An identifier is an ASCII alphanumeric-leading component using
letters, digits, `.`, `_`, `+` or `-`, or a scoped identifier of the form
`@scope/name` with two such components; the complete identifier is at most
255 characters. These are identifiers, not filesystem paths. `asset_inventory`
is an array of 1–1000 entries sorted by unique `name`, each containing exactly
an alphanumeric-leading ASCII asset name (at most 255 characters, using those
same component characters), nonnegative integer `size` up to 2^63-1, and
lowercase hex `sha256`. `inventory_digest` is `sha256:` plus the digest of the UTF-8
encoding of this array as Python `json.dumps(assets, ensure_ascii=True,
sort_keys=True, separators=(",", ":"))`, without a trailing newline. The
release owner must adopt this canonical representation, verify the actual
individual asset bytes, and compare it to the reviewed stable inventory.
The target identifier must be 1–512 printable nonspace ASCII characters;
full refs are at most 255 characters; the stable version is at most 64
characters. Numeric identities must be positive and at most 2^63-1. The
serialized authorization must fit the artifact bridge's 65536-byte limit,
leaving space for stage-only receipt fields. `archive_sha256` and
`bundle_sha256` are lowercase hex; `attestation_digest`
and `release_notes_digest` use `sha256:` plus lowercase hex. The archive
digest is bound by the verified predicate; the bundle digest is the attestation
subject. These values may not come from the request alone.

The bundle path is relative, valid UTF-8 up to 1024 bytes, and contains no
drive prefix, control character, backslash, or empty, `.` or `..` component.
The signed receipt binds this exact path and a SHA-256 digest of the exact
stage-final authorization bytes. That digest identifies the bytes; independent
verification must still establish their authenticity and eligibility.

The adapter must independently establish the producer workflow and executed
revision, run and its revision, attempt, job, and check-run association. A
check-run ID stated in an artifact predicate is not by itself proof of which
job signed. Validating or rechecking these fields merely binds the authorization
snapshot; it does not independently authenticate them. This producer job
binding and the release-owner receipt verifier remain unqualified.
Revalidation must reproduce the full identity and inventory while independently
re-reading all mutable eligibility, opt-in and protections. JSON is an output
of trusted verification, not an attestation.
The attestation digest pins the `dsse-cert-sha256-v1` identity of the verified
DSSE envelope and signing certificate described in the environment-planning
script guide. It is not an independent signature or a complete transparency
bundle; the verifier must independently check the full attestation each time.
The owner must qualify and pin the verifier and GitHub CLI, since changes to
their output can cause otherwise equivalent results to fail closed.

The stage job uses one repository-scoped `deploy-stage` concurrency group with
`queue: max` and no cancellation. It reauthorizes after approval and queueing,
and the reviewed artifact bridge independently checks the signed predicate in
preflight, after queueing, and again immediately before the first target write.
It downloads the exact artifact ID, verifies its archive and bundle digests, and
reauthorizes again immediately before the first target write. It rechecks the
downloaded bundle after authorization and artifact verification, before invoking
deploy. The bridge is a handoff check, not an authorization decision; actual
signer provenance and the owner controls remain activation prerequisites. Trusted deploy and integration
adapters consume the verified authorization and archive from runner temp. They
must not execute candidate-controlled local code with stage credentials. The
integration adapter verifies the actual serving revision throughout its suite
using the testing owner's revision-bound route or equivalent authoritative
proof. `verify-serving` independently checks the target's revision and asset
digests after integration. Failure or cancellation yields no evidence.

Before recording success, the job reauthorizes once more to reject a
superseded candidate or revoked opt-in, then checks the archive digest again
before passing the archive to the evidence adapter. These local checks do not
protect against a malicious trusted adapter, concurrent mutation after the check,
or a target that serves different bytes. The trusted `record-evidence` adapter
must create durable signed evidence binding the complete candidate or squash
identity, trusted stage workflow and job, run and attempt, artifact ID,
archive and attestation digests, target, verified serving revision, asset
inventory, and passing integration verdict. The release owner independently
verifies the receipt and confirms the exact stage workflow, run attempt, and
job completed successfully before using it for publication. A receipt recorded
before a job is cancelled or fails is not passing stage evidence. The stage
lock must remain held through this step. Candidate and post-merge controllers
must use the same concurrency group when adapting this workflow.

The locked job supplies `STAGE_CHECK_RUN_ID` from GitHub's `job.check_run_id`
context and `STAGE_RUN_ID` and `STAGE_RUN_ATTEMPT` from the GitHub run context
to `record-evidence`. It rejects absent or invalid IDs, values outside the
receipt's positive signed 64-bit range, and a disagreement with the runner's
run and attempt before any target write. The recorder must bind
all three values into the signed receipt, together with the repository and the
reviewed stage workflow identity; it must not take those identities from the
request. The check-run ID names the current check run. The release verifier
must independently read the complete job list for the exact attempt, verify
the matching job's check-run identity and successful completion, and reject
missing or ambiguous results. A matching numeric value alone does not prove
that a receipt was signed by that job or that it completed successfully.
GitHub documents `job.check_run_id` for GitHub.com; the template fails closed
if the context is unavailable, including unsupported GitHub Enterprise Server
installations. See [GitHub's job context reference](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#job-context).

Preflight and the stage job each mint a repository-scoped metadata App token
using `REPO_INIT_PREFLIGHT_APP_ID` and `REPO_INIT_PREFLIGHT_APP_PRIVATE_KEY`.
The dedicated App installation is limited to this repository with Variables
read and mandatory Metadata read; it has no deploy or release write permissions.
Artifact verification and owner adapters use the separate job token described
above. The adapter must obtain its own qualified opt-in evidence; the reader
step does not pass its App token to the adapter or make authorization checks
atomic. The stage job mints a fresh reader token after approval and queueing and
re-reads `REPO_INIT_STAGE_ENABLED` immediately before target writes and before
recording evidence. A missing App, unreadable variable, or value other than
`true` stops the job.

The environment owner must verify that the App installation is limited to the
named repository and to the approved read-only permissions, and must check the
reserved metadata-reader secret name for collisions at repository, organization,
and stage-environment scope. The preflight resolves the secret before entering
the environment; the stage job resolves it again after entry, where a same-name
environment secret can take precedence. An unexpected or unreadable scope,
installation, or collision blocks activation and the stage authorization.

`id-token: write` is scoped to the stage job for an owner-approved OIDC
adapter. Bind the provider's credential policy to the trusted workflow,
repository, stage environment and target. The authorization adapter must not
mint credentials. Do not include release credentials, shell-evaluate request
contents, or expose secrets to untrusted candidate artifacts. A target that
cannot enforce the identity boundary remains blocked.

GitHub supports `queue: max`, but actionlint 1.7.12 does not yet recognize it.
For this template, run actionlint with the narrowly scoped ignore for the
unexpected `queue` key and separately assert that this key is `max` and the
group is `deploy-stage` in the rendered workflow.
