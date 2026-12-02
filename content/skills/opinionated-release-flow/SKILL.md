---
name: opinionated-release-flow
description: Plan and implement a GitHub release train with a signed App proposal, candidate and exact-squash stage evidence, and a protected immutable stable release. Use when coordinating a single repository release train or migrating an existing publisher.
---

# Opinionated release flow

Use the repository brief and maintainer selections to produce the same scoped
contributions for standalone and guided use. Identify the repository and its
protected default branch, release version and package owner, existing writers,
tags, releases and changelog boundary, release App, trusted workflows, stage
target and integration command, approved squash path, and effective settings.
Record input origins, owners and verification commands. Reuse compatible
configuration and preserve handwritten notes and unrelated settings; report
ambiguous or conflicting ownership as blocked. Discovery and dry runs create no
environments, releases, tags, or required checks.

The protected default-branch controller observes an App-authored release PR,
builds and stages its exact final head H, then stages a separate build of the
actual reviewed squash commit S after merge. The stable publisher requires both
independently verified stage results and the exact staged asset inventory before
creating a protected tag on S. The rolling RC stays an unpublished draft.
Serialize writers, reject stale heads and mixed attempts, and reconcile a retry
against the frozen tag and draft rather than replacing conflicting objects.
Route versioning and registry handoff to release automation, workflow wiring to
workflow planning, environment and independent protection to environment
planning, and settings changes to repository configuration.

For each stage result, use the [stage evidence contract](assets/release/evidence.md)
and its versioned receipt codec. A receipt is data, not proof: verify the signer
against an independently qualified, job-bound signing authority, the exact
successful workflow attempt and job, producer attestation and artifact bytes,
and the target's actual serving revision and integration result. Recheck live
opt-in and authorization after waits and before key use or target writes.
Missing, ambiguous, or unqualified controls block the affected activation.
The release App private key remains in the protected release environment; do
not expose it to builds, stage targets, receipt signers, or discovery.

Produce a contribution for each selected destination with capability and owner,
template and variant, sources and destinations, scoped current and proposed
values, verification command and working directory, and status `create`,
`reuse`, `edit`, or `blocked`. A repeated identical preview must be empty.
Keep publication blocked until the selected signer, target observer, operation
verifier, admission and authorization fences, and publisher are independently
qualified, including the real candidate-to-squash and retry paths.

The [read-only preview](assets/release/preview.py) compares bounded destinations
for standalone or guided selections. Its [Git-cliff adapter](assets/release/changelog.py)
renders a limited squash-message subset over an explicitly supplied baseline and
head, preserves prior managed releases and handwritten content, and reports a
reviewable section edit. Independently verify the baseline, tool pin and policy;
the preview is not release authorization. It blocks ambiguous boundaries,
unsupported messages and unauthenticated housekeeping instead of omitting them.
Proposal, RC and stable workflow templates remain unavailable. An empty change
list with blocked contributions is not a successful idempotence check.
