# Workflow graph evidence component

`graph_evidence.py` is an evidence checker used by the host's optional
preflight ingress. It is not an admission fence. It cannot by itself authorize a deployment,
protect environment credentials, or prove that GitHub's callback applies to a
particular attempt. The independent verifier and fence requirements still apply.

Configure `GraphConfig` only in reviewed server-side configuration. Each digest
in `reviewed_sha256` must be independently reviewed against the **entire exact
workflow byte sequence** and bound to this repository, workflow path and event.
The reviewer must verify that the workflow has exactly one static protected job,
with the intended attempt-1 job-level condition, and one non-environment
preflight job, whose unique static displayed name is `preflight_job_name`.
Configure `expected_job_names` as exactly the two distinct, reviewed static
display names of those jobs. Reject reusable-workflow calls, dynamic environment
names, matrices, duplicate job names and any other graph feature that could add or redirect a protected
job. Reviewers must separately constrain scripts and actions to avoid untrusted
side effects. A digest does not prove these semantic properties by itself. Do not
accept digests from tokens, webhooks, workflow inputs, or repository data without
independent review. A change of even one byte requires a newly reviewed digest.

The checker requires three separately trusted adapters:

`oidc_validator.py` and `graph_github.py` supply implementations of these
interfaces. The opt-in host preflight composes them as described in
[PREFLIGHT.md](PREFLIGHT.md). The OIDC adapter
requires the system TLS trust store and OpenSSL; the GitHub reader requires a
repository-scoped token with `actions: read` and `contents: read`. Both must be
qualified for the operator's deployment before use.

- `validate_token(token, issuer, audience)` returns a claims dictionary only
  after cryptographically validating the signed JWT, a fixed GitHub issuer,
  trusted GitHub JWKS and allowed signature algorithms, exact audience and
  expiration/not-before/issued-at. It must reject algorithm and key substitution,
  malformed or duplicate claims, and invalid timestamps. It must not accept a
  caller-supplied claims object or issuer/key URL as authentication. The checker
  repeats binding and time checks but does not implement JWT verification.
- `list_jobs(run_id, attempt)` queries the authenticated GitHub attempt-specific
  jobs endpoint, follows all pages to exhaustion, and returns `JobListing` with
  `complete=True` only if all pages were retrieved consistently and uniquely.
  It must fail closed on pagination or authentication failures. The host sets a
  two-job reader limit and rejects a larger reported total before fetching
  additional pages. This bounds work, not jobs GitHub might schedule later.
  A read-only fixture check accepted a completed two-job attempt and rejected
  a completed three-job attempt with the limit set to two. Each job carries
  GitHub's `id`, `run_id`, `run_attempt`, `name`, `head_sha` and `check_run_url`.
  The configured API origin and repository determine the exact allowed check-run
  URL; the signed OIDC check-run ID must match its final path component. The API
  job ID is a separate identity, retained and pinned independently. A bare assertion of
  completeness from untrusted input is not evidence. Use the graph reader's
  bounded pagination rather than the host client's unpaginated `get` method.
- `read_workflow(path, commit_sha)` obtains raw file bytes from the configured
  repository at exactly that immutable commit, rejecting redirects across
  origins, non-files, truncation and ambiguous results. It must not resolve a
  branch, a mutable tag, or a caller-selected repository. The commit is taken
  from the validated `workflow_sha` claim, not assumed to equal the run's head
  SHA; this distinction matters for `workflow_run`.

A trusted host passes the verified protection-policy snapshot and the raw OIDC
JWT, not parsed requester claims. The token's check run must identify the named
preflight in the complete attempt-specific list. At preflight submission, every
observed job name must be in the configured set; the dependent job may not yet
be listed. At each policy operation check, the host fetches the complete current
job list again, requires exactly both expected names, and rechecks the signed
preflight check-run URL and the original, separately pinned preflight job ID.
Every listed job must report the exact authenticated
run head SHA; a missing or inconsistent SHA denies. This is a cross-check, not
proof of the environment target. It requires the preflight job to be completed with a
success conclusion and the protected job to be waiting with an explicit null
conclusion. Other or unavailable job states deny; initial preflight submission
may occur while that preflight job is still running. The first successful policy match pins the protected
job ID in the evidence record; later matches reject a replacement ID. Missing,
additional, duplicate, replaced, or unreadable jobs deny. A current job list is not a complete proof of jobs that could be
scheduled later, and names do not prove which environment a job targets. The
signed `ref_type` must be `branch`. GitHub may include `job_workflow_ref` and
`job_workflow_sha` for an
ordinary job; both must be absent or both must exactly match the caller workflow
ref and commit. Matching claims do not prove the absence of reusable workflow
calls; that property requires independent review of the allowlisted bytes. The
result is `False` on missing, mismatched, malformed or unavailable evidence.
Tokens and claims must not be logged. Protect any stored evidence and use the
token's short lifetime.

In a [two-job timing fixture](https://github.com/aRustyDev/issue-868-protection-fixture/actions/runs/46332556220),
the attempt-specific jobs endpoint listed only the running preflight while its
dependent job had not yet been scheduled. This observed behavior explains why
the initial check permits a subset; the later checks require the complete pair.

In a [disposable GitHub fixture](https://github.com/aRustyDev/issue-868-protection-fixture/actions/runs/46230354029),
two sibling jobs exercised this checker with in-memory JWT signature validation,
the live attempt-specific jobs API, workflow bytes at the signed commit, and a
separately configured test digest. Each job's own identity passed; the second
job was rejected when presented as the first. The fixture used a non-default
branch and no protected environment. Its digest tested byte binding, not the
reviewed production graph contract or an independent host receipt.

A subsequent [fixture run](https://github.com/aRustyDev/issue-868-protection-fixture/actions/runs/46231148943)
used the supplied OIDC and GitHub adapters with real signed tokens and the
workflow's scoped `GITHUB_TOKEN`. Both jobs validated their own identity, and
the sibling was rejected when presented as the other job. A separate read used
a short-lived test App installation token with `actions: read` and
`contents: read` to retrieve the complete job list and immutable workflow bytes.
The fixture used placeholder release-App identities. These tests used a
non-default branch without a protected environment; they do not qualify App
separation, production trust configuration, receipt delivery, or a fence.

Before any operational use, independently qualify the adapters, the binding
between GitHub's OIDC `workflow_sha`, `workflow_ref`, `check_run_id` and the
executed job graph for every selected trigger and rerun mode, and that the
attempt-1 condition prevents every later protected job from being admitted.
Test opt-in revocation, changing protections, other workflows naming the same
environment, administrative bypass, and delayed callbacks. Those controls are
outside this component. Passing local tests or a disposable fixture does not
establish an atomic attempt binding or qualify the fence.

GitHub's [OIDC claim reference](https://docs.github.com/en/actions/reference/security/oidc)
describes the claims; it does not qualify this integration.
