# Stage evidence and publication contract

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
listing, and consumes the challenge before signing. The verifier independently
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
proof.

`release_pair.py` compares the two canonical receipts with reviewed repository,
PR, source, workflow, version, target, package and notes pins. It requires
independent signature, producer, target and merge verifiers and hashes the
actual stable asset bytes against S's inventory. These callbacks are trust
boundaries, not default implementations. Before a real publisher writes,
recheck authorization and eligibility under the qualified single-writer fence,
and ensure the publisher uses the exact verified bytes. The publisher must
verify protected-tag and immutable-release policy, freeze the reviewed identity
in the annotated tag, reconcile partial drafts without overwriting conflicts,
and read back the published tag, assets and release attestation. A missing or
uncertain control blocks publication; no local parser or positive callback
alone establishes independent custody or removes the #868 activation blockers.
The [GitHub CLI release verifier](https://cli.github.com/manual/gh_release_verify)
checks the signed release attestation; its
[asset verifier](https://cli.github.com/manual/gh_release_verify-asset) checks
individual file bytes against that release. The CLI, its configuration and
trust roots must themselves be pinned and reviewed.
