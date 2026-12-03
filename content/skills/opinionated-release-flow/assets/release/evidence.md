# Stage evidence and publication contract

`proposal_issuance.py` prepares one exact reviewed release-file manifest and
uses GitHub's `createCommitOnBranch` expected-head precondition under a required
repository-wide durable writer ticket. It emits unsigned #847 subject and
predicate bytes using the SHA from that mutation's authenticated response; a
separate trusted verifier must establish App identity, exact response
attribution, GitHub signature, parent and resulting file changes. A pending
ticket survives a crash and must exclude all proposal, RC and stable writers;
ambiguous results require quarantine and independent reconciliation. A
successful return remains issuance-pending until a separately qualified
attestation producer completes the handoff. This module does not provide the
admission fence, writer authority, signing service, PR creation or live App
qualification. Its synthetic tests and callbacks are not proof of those
controls; the release App private key stays in the GitHub environment.

Record two separate stage results. The candidate result identifies the reviewed
release PR and its final head H; the squash result identifies the same PR and H,
the actual squash commit S, its authorizing push, and the stable asset
inventory. Both bind the same approved release-notes digest; changed notes
require a fresh reviewed proposal. Candidate bytes may differ from squash bytes.
Only the verified squash inventory authorizes stable publication. Both results
must identify their own producer and stage workflow, run, attempt and job,
artifact ID, archive and bundle digests, exact controller and workflow
revisions, target, immutable target version, target-observation digest, serving
revision, passing integration and an integration-evidence digest. Use the
bounded canonical format in `receipt.py`; parsing it does not authenticate any
field. `receipt_from_authorization.py` maps the exact v2 stage authorization
and independently checked stage, target and integration evidence into unsigned
receipt bytes. Its callbacks remain required trust boundaries, and it is not a
deployed `record-evidence` adapter.

`job_witness.py` defines a separate signing witness for the receipt digest.
The host supplies the expected repository, workflow revision, run, attempt,
job and check-run identity, obtains a one-time challenge, validates the GitHub
OIDC token for the digest-bound audience, independently reads the complete job
listing, and consumes the challenge before signing. The signer requires a
durable consumed-state check and samples the job, token and challenge again
before returning an envelope. These samples are not an atomic fence. Existing
hosts without `check_consumed` fail closed and must migrate their independently
qualified nonce store before issuing new witnesses. Their job lookup must also
independently check the latest attempt; reading only the requested attempt does
not establish freshness. The supplied integer-clock check denies if a
consumed-state read crosses a one-second boundary; this conservative freshness
condition can cause intermittent denial and depends on a trustworthy clock. The
signer must keep signature bytes private until the host's checks complete;
withholding the envelope cannot retract an earlier disclosure. The verifier independently
pins the SHA-256 fingerprint of the Ed25519 public key's SubjectPublicKeyInfo
DER and the expected job identity, checks the signature against a captured key
matching that pin, and separately checks that the exact job completed
successfully. GitHub's signed check-run ID
identifies a job, not the step that requested the token: the entire executed
job, workflow graph, runner and signer ingress require independent review.
`stage_receipt_verifier.py` binds the witness to the exact canonical receipt
bytes and rechecks the completed job; its independent provenance and historical
target callbacks still require qualified implementations. The witness primitive
does not supply a durable nonce store or protected signing host. Its key is
distinct from the release App key, which stays in the
GitHub release environment. Never persist the short-lived OIDC token as a
receipt or select trust anchors from receipt contents.

`producer_provenance.py` binds the receipt's producer fields to bounded GitHub
artifact and attestation verification. It snapshots #868's verifier helper and
the GitHub CLI against independently supplied digests, checks the independently
pinned archive, bundle and attestation identity, and brackets the reads with an
exact latest successful completed-attempt reader and graph control. It never
replaces or weakens #868's completed-run gate. A separately
signed **producer-purpose** witness binds those facts to an independently
pinned producer job, without requiring that unprivileged job to enter an
environment. A fresh complete successful attempt lookup and an independent
executed-graph and issuance verifier are mandatory. The latter must establish
checkout/build handoff, attestation issuance by that job, absence of competing
issuers, and absence of release-key access. A job-bound signature over claims
alone cannot prove those facts. This adapter does not provision that verifier
or producer witness authority. The candidate path supports a default-branch
`workflow_run` controller only with independently pinned PR/repository IDs,
full refs, H, and observer workflow path, ID, revision, bytes, event, run,
attempt, job and check-run identity. These pins enter the signed producer
evidence. A separate `verify_candidate_association` control must establish
that the exact successful upstream observer triggered this controller, bind
its independently obtained event-time H and unique PR association, and re-read
the open same-repository PR's head and refs before and after artifact checks.
It must not infer event-time H from mutable nested PR fields on a run. The
graph control must prove the controller checked out and built H and kept
candidate code outside credentialed jobs. Neither callback, this module, nor
bracketing is an independently protected authority or an atomic writer fence.
`github_candidate_association.py` supplies a bounded read-only adapter for
the pinned observer attempt, job pages, workflow bytes and current PR. It checks
latest-attempt status and brackets controller and PR reads; it never treats the
nested PR head on a run as event-time evidence. It requires a separately
protected `verify_event_link` authority to authenticate the exact downstream
controller to upstream observer run/attempt, event-time H and executed graph,
and enforce freshness and replay exclusion. A signed upstream webhook, OIDC
audience or a callback returning true does not provide this linkage. Credential
custody, event linkage, eligibility, ABA fencing and live GitHub mapping remain
unqualified. Focused tests use synthetic controls and transport; real PR mapping,
reruns, signer and producer qualification remain blocked.

`pr_job_identity.py` separately models the observer's PR job rather than
reusing the branch-only witness identity. It expects host-pinned OIDC merge
ref/SHA, base/head claims and workflow identity against a signed token, while independently
checking REST run/job head H, latest and exact attempts, complete job listing,
and reviewed workflow bytes. It does not infer event-time H from nested PR
data. A separately protected event/graph control, nonce consumption, observer
to controller binding and durable history remain mandatory. Actual PR OIDC
claims, REST mapping, independent reader/graph controls and custody have not
been live-qualified; synthetic RSA tests do not establish those facts.

`github_pr_observer_reader.py` supplies scoped read-only attempt, job and
workflow observations for that checker; `pr_observer_witness.py` supplies a
purpose-separated issuer that consumes a host-provided nonce before signing
and rechecks identity afterward. Neither supplies the durable nonce store,
authenticated event truth, protected signer, completed-job evidence or the
observer-to-controller link. A signed projection is not proof that the job
captured its actual event. Synthetic tests do not qualify the reader credential,
GitHub PR claims, execution graph, anti-replay custody or writer fence.

`dynamodb_witness_nonce.py` provides conditional reservation and consumption
with permanent binding and nonce tombstones. It requires a separately protected
durable quarantine gate that records the exact write intent before submission
and blocks uncertain outcomes until independently reconciled and drained. The
adapter does not provide that gate, protected table or administrator custody,
anti-rollback, trusted time, recovery or an admission fence. Tests use synthetic
DynamoDB and gate implementations; no live AWS qualification is claimed.

`pr_observer_completed.py` verifies the pinned signed witness against fresh
latest and exact completed-success attempt data, requires all observed jobs
to succeed in the same attempt, and rechecks after the event and history
controls. `pr_controller_link.py` binds that exact witness and projection into
the controller's candidate policy and producer evidence. Both still require
separately protected event, graph and durable replay/order authorities; the
controller's actual triggering event is not proven by matching REST fields.
The reads are sampled, and no admission or atomic writer fence is supplied.

`controller_event_witness.py` binds a bounded workflow-run event digest, exact
observer witness, and pinned controller job to a purpose-separated signed
projection. It consumes a host-provided nonce and rechecks the controller and
completed observer around signing. A separately protected capture and graph
authority must still prove the submitted event bytes were the actual trigger;
the module does not provide that authority, durable replay custody, ingress or
an atomic fence. Its tests use synthetic tokens, events and controls.

`controller_event_capture.py` can read a bounded event file from an
independently pinned runner path and checks the pinned controller context. It
does not send data or request a token. File and context checks are sampled:
they do not authenticate GitHub origin, exclude an intervening writer, or
prevent an ABA change. The runner, capture code and graph must be separately
protected; actual GitHub runner path compatibility remains unqualified. Raw
event bytes and traceback locals can contain sensitive data and must not be
logged.

`producer_history.py` provides a retained-record primitive for supported
producer paths. Capture reruns the completed-attempt, graph, artifact and
attestation verifier against the exact receipt before a separate history signer
signs its canonical manifest. The manifest binds that receipt, the full pinned
producer-evidence digest, producer witness and witness key, and verifier/CLI
binary digests. A later verifier checks both signatures against independently
pinned keys and requires a separate protected history authority to verify
honest capture, exact attempt, durable retention, freshness and H-before-S
ordering. The signed manifest and a callback returning true are not evidence
that those authorities exist. No storage, anti-rollback, publisher admission,
or protected association authority is supplied. Candidate capture requires
the live association control while the PR is eligible; later verification
requires the separately protected historical authority. Synthetic tests mock
artifact transport; real H/S retention, independent custody and job graph
remain blocked.

The draft `verify_provenance` interface requires `reader=` with
`GitHubAttemptReader(state='completed_success')` and its exact `credential=`
object; the earlier raw `token=` / `lookup_completed_attempt=` interface is no
longer supported. Bind those independently configured inputs and the graph
control in a host closure when supplying the single-argument callback expected
by stage or pair verification. Credential checks bracket each bounded CLI call,
but they do not revoke or drain a request already in flight.

`producer_witness.py` provides an environment-free producer-purpose OIDC
challenge and Ed25519 witness for that adapter. The issuer requires a distinct
digest-bound audience, exact signed run/attempt/check-run claims, independently
looked-up in-progress job data, a mandatory graph and artifact/issuer control,
and an independently protected durable nonce authority. The authority must
reject every second nonce for the same binding, retain tombstones and quarantine
uncertain outcomes; expiry is checked again before signing and return. The
host must independently enforce admission, rate limits and bounded storage.
The signature is verified with a separately pinned public key, and a signer must
retain it privately until all post-sign checks finish. The included tests use
synthetic keys, a fake in-memory store and fake graph controls; no host or
independent authority is provisioned. The existing artifact verifier requires a
completed run, so it cannot independently supply the in-progress evidence
needed by this issuer. An independently qualified observer is still required.

`github_attempt_reader.py` provides a fixed-GitHub-origin, read-only reader
for an independently pinned stage or producer attempt. It checks the current
and exact attempt before and after reading every job page and the reviewed
workflow bytes. Its required credential verifier must independently authenticate
the actual App, installation, repository-only read scope, expiry and revocation;
listing a single repository does not prove token permissions or identity. The
reader cannot establish an executed graph or exclude future jobs or writers.

`producer_in_progress.py` is a separate producer-witness evidence callback. It
snapshots the independently pinned #868 verifier and GitHub CLI, reuses that
verifier's DSSE identity and CLI version checks, fetches bounded artifact bytes,
verifies the exact bundle using `gh attestation verify`, and brackets the reads
with the exact in-progress attempt reader and required independent graph control.
The expected artifact and attestation identities must themselves be resolved and
pinned independently, not accepted from the requester. The graph control must
prove the build-to-attestation handoff, exclude competing issuers and secret
access, and account for jobs scheduled later. Artifact metadata alone identifies
a run, not the producing job or attempt. The pinned GitHub CLI, its TLS/trust
roots and artifact-download redirect handling are separate trust boundaries.
The observer changes no #868 completed-run gate and does not show the job later
succeeded, retain H evidence or provide an admission fence. Tests exercise
synthetic CLI output and an optional previously verified fixture attestation;
actual in-progress artifact and attestation visibility remain unqualified.

The stage owner must independently authenticate the actual target and its
serving state during integration and preserve a trustworthy observation for
each result. A current read after S replaces H cannot prove that H was served.
`lambda_target.py` provides a point-in-time Lambda alias, immutable version and
inner ZIP digest check around a trusted integration suite. A required,
independently trusted configuration verifier must check the exact provider
response before and after integration, including runtime, handler, role,
layers, environment, VPC, filesystems and other execution-relevant fields.
The adapter also compares the bounded complete configurations in memory, apart
from transport metadata, and records only the version, configuration revision
and runtime-version identity when available. Raw environment values and
unkeyed digests of them must not be recorded or logged. Authenticated AWS reads,
the verifier, the integration runner and target administration remain trust
boundaries; the adapter cannot rule out transient changes, managed-runtime
updates, alternate traffic, or later changes. It does not itself sign or store
proof. On failure it drops its comparison snapshots before raising; traceback
frames can still reference caller-owned clients and callbacks, so the host must
control their sensitive state and any traceback-local collection.

`lambda_integration.py` connects that observer to a bounded, ordered suite of
real synchronous invocations through a host-supplied AWS client. Each reviewed
case pins its exact nonsecret request bytes and request digest, as well as the
expected digest of a nonsecret response. The v2 integration record includes both
digests, and `target_history.py` requires independently configured exact
`(name, request_sha256, response_sha256)` pins for every ordered case. It rejects
v1 or name-only evidence; a fresh v2 run and signature are required. Every successful invocation must report the
pinned executed version. One execution produces both the observer's
`IntegrationResult` and the canonical named-case bytes expected by
`target_history.py`; it does not rerun the suite or emit request or response
bodies. The host must independently authenticate the client and its target,
pin and protect the suite, enforce SDK network timeouts, verify the complete
target configuration and executed workflow graph, exclude unauthorized
writers, and sign and durably retain the history. The adapter's elapsed-time
checks cannot interrupt an already-blocked SDK request. It does not establish
the source revision, independent custody, admission or #868 qualification.
Request or response digests must not be used for secret or low-entropy sensitive values.
Caller-owned clients, callbacks and cases can remain in traceback frames; a
separate exception active in the caller can also become ambient context.

`release_pair.py` compares the two canonical receipts with reviewed repository,
PR, source, workflow, version, target, package and notes pins. It requires
independent signature, producer, target and merge verifiers and hashes the
actual stable asset bytes against S's inventory. These callbacks are trust
boundaries, not default implementations. `StageEvidenceProvider` offers a
`verify_publisher_receipt` bridge for the pair's signature callback: it
resolves material once, requires its canonical bytes to equal the publisher's
supplied bytes, and verifies that captured witness, job and other controls.
The host must independently bind the snapshot and run used for each receipt;
an operation identity alone omits receipt fields and is not a byte binding.
This bridge does not provision its controls or replace the pair's independent
provenance, historical target and merge checks. Before a real publisher writes,
recheck authorization and eligibility under the qualified single-writer fence,
and ensure the publisher uses the exact verified bytes. The publisher must
verify protected-tag and immutable-release policy, freeze the reviewed identity
in the annotated tag, reconcile partial drafts without overwriting conflicts,
and read back the published tag, assets and release attestation. A missing or
uncertain control blocks publication; no local parser or positive callback
alone establishes independent custody or removes the #868 activation blockers.
The publisher snapshots frozen witness records and rechecks them, the tag,
draft and inventory after authorization before applicable effects. These are
sampled reads, not an atomic fence against later or in-flight writes.

`github_merge_verifier.py` provides a bounded read-only merge adapter for the
pair. It checks the merged PR and unique S-to-PR association, GitHub's signature
verification for S, and
ancestry from the pinned push's before commit through S and its after commit to
the current base tip. Its separately protected authority must authenticate the
event-time push and run attempt, squash method, final-H review and policy, and
maintain the authorization and writer fence. A one-parent commit, merge SHA,
sampled ancestry, or callback result alone does not establish those facts.
Synthetic tests exercise denials; a fixture read matched API response shapes
but did not qualify a live merge or publication.
The [GitHub CLI release verifier](https://cli.github.com/manual/gh_release_verify)
checks the signed release attestation; its
[asset verifier](https://cli.github.com/manual/gh_release_verify-asset) checks
individual file bytes against that release. The CLI, its configuration and
trust roots must themselves be pinned and reviewed. The publication verifier
snapshots and rechecks witness records around release verification; these reads
remain non-atomic. An explicit `AttestationWait` can poll the exact frozen
tag-object subject with the fixed-origin GitHub client before the one full
verification. Only two strict, HTTP-200 empty pages with no ambiguous Link are
treated as not yet visible; nonempty results still require cryptographic
verification, and errors, malformed data and conflicting links deny rather
than retry. Poll count and between-operation time are bounded; blocking calls
cannot be interrupted by that budget. The same release App installation token
needs Attestations: read, whose effective grant the host must verify before any
write; a 403 discovered after publication leaves the release unfinished. The
SHA-1 subject path follows the pinned GitHub CLI and
has been observed publicly, but private-repository, delayed visibility and
permission behavior are not live-qualified. An empty response is only a
visibility observation, not proof that no attestation exists. This does not
replace independently enforced authorization or the writer fence.
