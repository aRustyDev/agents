# Opt-in preflight evidence ingress

This component is an additional operation prerequisite, **not an admission or
authorization fence**. The host continues to require both independently
qualified fences and an independently qualified operation verifier. A live
fixture and these local tests do not qualify any of them.

To opt in, add a `preflight` object to the trusted host settings with the
fields of `graph_evidence.GraphConfig`: `repository_id`, `run_workflow_id`,
`workflow_ref`, `workflow_path`, `default_ref`, `event`, `audience`,
`preflight_job_name`, `expected_job_names` (an array of the two reviewed static
display names), and `reviewed_sha256` (an array of independently reviewed
lowercase SHA-256 workflow-byte digests). The names array is now required;
previous opt-in settings without it fail closed at startup.
For several workflows, put one to three exact graph configuration objects in
`preflight.workflows` and put the shared reader in `preflight.reader`. Each
graph configuration must match one policy rule on its numeric workflow ID,
path, and event. Duplicate IDs with the same path and event, and duplicate
signed workflow references with the same event, fail startup. The original
single-workflow form remains available. In either form, include the separate
reader App configuration:

```json
"reader": {
  "app_id": 123,
  "installation_id": 456,
  "private_key_path": "/absolute/private/reader-app-key.pem"
}
```

The numeric IDs and the canonical absolute key path must identify a reader App
and installation distinct from both the policy and release Apps and their
installations. The reader key path must also be distinct from the policy key,
including hard links. Do not use the release App key, which stays in the GitHub
environment secret. Configure the reader installation with exactly Actions:
read, Contents: read, and mandatory Metadata: read; the host checks the App ID,
installation ID, and accepted grants before issuing a repository-scoped token
that requests only Actions and Contents read. Unknown or additional grants,
including any write grant, fail closed. Operators must independently review
the App's other installations, key custody, administrators, and later permission
changes; a snapshot of one installation does not exclude other writers.

Every graph read uses a managed reader lease. The host attempts revocation of
the exact returned token and requires HTTP 204 before accepting preflight
evidence or pinning a protected job. Failed or ambiguous reads or revocation
deny that operation. A lost or malformed issuance response, process crash, or
lost revocation response can leave a token's state unknown; do not infer that it
was revoked. A trusted operator must prevent retry until independently reviewed,
but this process does **not** enforce a durable or shared quarantine for reader
issuance or revocation uncertainty: a later request can be attempted and process
restart loses local evidence. Release activation remains blocked until an
independent control preserves the required quarantine across requests and
restarts. Even HTTP 204 does not prove that earlier requests have drained or
that independently controlled writers are excluded. The reader App, its grants
and credentials still require independent inventory and qualification; this is
not an admission or authorization fence.

**Upgrade:** Earlier host versions minted the policy App's deployment-write
token for preflight reads without settling that token in the preflight path.
Stop and independently drain old hosts and preflight ingress, investigate all
possibly issued tokens and in-flight requests, and retain release quarantine
until their outcomes are independently settled. Existing preflight settings
without the separate reader configuration fail closed; do not re-enable them
by reusing the policy or release App. The release App key stays in its GitHub
environment secret.
`api_origin` defaults to `https://api.github.com` and must exactly match the
reviewed policy host origin; configure it explicitly for another supported
origin. The check-run URLs returned by the reader must use that origin and the
configured repository. API job IDs and signed OIDC check-run IDs are distinct
identities and are both pinned. Existing experimental durable preflight stores
use an earlier record and configuration digest and cannot be reopened; keep
them blocked for independently reviewed offline reconciliation rather than
reinitializing them.
The identity and
event must match one
configured policy rule, the ref must name that repository's default branch, and
the policy App needs Contents read as well as its other required permissions.
Read [GRAPH.md](GRAPH.md) before selecting or reviewing a digest. An omitted
workflow fails the preflight check when another workflow opts in. The host
selects the ingress configuration from authenticated workflow claims and selects
the policy check from the authoritative workflow ID, path, and event. Each
workflow has a separate evidence store. The production verifier and independent
controls still apply to every operation. Omit the object to retain the existing
host interface.

In a [disposable fixture run](https://github.com/aRustyDev/issue-868-protection-fixture/actions/runs/46332905161),
the preflight ingress used the GitHub OIDC validator and a test App's scoped
read-only installation token. It accepted the expected job, rejected a sibling
job, and matched the expected run twice while rejecting a different attempt.
Fixture-injected extra-job and changed protected-job-ID responses were rejected;
those mutations were simulated, not GitHub-side attacks. Its webhook handler
was deny-only; no deployment callback was sent. The fixture
exercised the ingress and adapters, not a production host, operation verifier,
or either independent fence.

The [paired-state fixture](https://github.com/aRustyDev/issue-868-protection-fixture/actions/runs/46337790178)
captured one live authorization-time job listing with preflight completed
successfully, the protected job waiting with no conclusion, and both job SHAs
matching the run. The host accepted that evidence; no callback was sent.

In a separate [cancellation fixture](https://github.com/aRustyDev/issue-868-protection-fixture/actions/runs/46339078167),
the same synthetic local preflight record matched real job data while the
protected job waited, then failed a fresh check after cancellation. It did not
test token authentication or make a callback; it cannot close the race after a
final read.

In a later [dependent-job fixture](https://github.com/aRustyDev/issue-868-protection-fixture/actions/runs/46333593390),
the host denied a match while GitHub listed only preflight and accepted after
the expected protected job appeared. An intentionally misconfigured
[three-job fixture](https://github.com/aRustyDev/issue-868-protection-fixture/actions/runs/46333762128)
matched while its third job was not yet listed, then failed the fresh check
when that job appeared. The test's digest deliberately approved an invalid
graph: it demonstrates why reviewed complete workflow bytes and an independent
fence remain necessary. Neither fixture sent a callback.

With this object, the operator's trusted control module exposes
`build_controls(config, evidence)` instead of `build_controls(config)`. The
host requires `evidence.matches(snapshot)` on *both* operation checks before
calling the operator verifier; the operator may also inspect that method. This
check does not replace operation-specific proofs or either fence.

The opt-in wrapper exposes `POST /preflight` over HTTPS, exact content type
`text/plain`, no query string, with a raw short-lived GitHub OIDC JWT in the
request body. The reviewed unprotected preflight job must obtain a token for the
configured audience, send it before the environment job can start, and fail its
job if the response is not 202. Do not put tokens in URLs, logs, artifacts,
outputs, or repository variables. Configure every ingress, proxy, WSGI server,
error reporter and trace collector to omit request bodies, authorization headers
and query strings; the supplied runner suppresses request-line logs. Use private
ingress where practical. A TLS terminator must securely set the WSGI scheme and
prevent direct backend access, just as for `/webhook`. The default JWT validator
fetches only the fixed GitHub issuer's JWKS, disables ambient HTTP proxies and
rejects redirects. It requires independently trusted TLS configuration and
OpenSSL; proxy exclusion does not protect a compromised trust store or runtime.

The endpoint validates the signed JWT and then independently checks exact job
membership and reviewed immutable workflow bytes. It stores only bound identity
fields and expiration in bounded process memory, never the JWT. Each policy
match re-reads the complete current attempt job list and requires
exactly the reviewed pair of job names, the original preflight check-run URL
and the separately pinned preflight job ID,
and the authenticated run head SHA on both job records.
When the protected job first appears, the record pins its API job ID and
check-run ID together; later snapshots must preserve both. This rejects an
inconsistent listing but does not bind a GitHub callback to that job or attempt.
The preflight job must have completed successfully and the protected job must
be waiting with an explicit null conclusion; other job states deny. The first
successful policy check pins the protected job ID; later checks must
see the same ID. Job/API failure or evidence expiry during that read denies. This costs extra
GitHub API calls and can deny when a dependent job has not yet appeared. Job
names alone do not identify the protected environment, prove future graph
closure, or prevent jobs from appearing after the last read. The token is a
bearer credential: an observer could replay it before expiry, but it can only
produce the same run-bound evidence and cannot extend its lifetime. Conflicting
replays, expired tokens, other runs/attempts and any verification failure are
rejected. Secure transport and log controls remain mandatory. Expiration is
checked at both policy validations. A still-valid identical token may be
resubmitted without changing the pin. Once a policy check pins a protected job,
the expired record remains as a process-local tombstone and renewed tokens for
that run are rejected; use a new workflow run. Once this process observes the
pinned record expired, a later wall-clock rollback cannot revive it. This does
not detect a clock error that occurs before expiry is observed; the host clock
remains a trusted dependency. An expired record that was never
pinned may be removed and replaced by another independently validated token
while the eligible attempt-1 preflight job is still able to obtain one.
Tombstones count against the bounded record capacity; exhaustion denies new
evidence instead of evicting pins.

The opt-in ingress and worker must share the same single process and evidence
instance. Pins are not shared between processes or hosts. Restart loses all
preflight records and pins. The SQLite queue keeps a claimed `processing`
delivery quarantined across restart, but this assumes the worker claimed the
delivery before its policy checks, all workers use the same durable queue, and
no operator clears that quarantine without investigation. These process-local
controls do not protect externally initiated callbacks or establish distributed
coordination.

`durable_preflight.py` is an experimental alternative that persists pins,
expiry tombstones and a clock watermark without storing tokens. It requires
explicit enrollment and is not wired into the host runner. It does not prevent
database rollback or provide a durable shared quarantine after an ambiguous
commit; a process-local storage error latch is lost on restart. See
[anti-rollback and recovery](ANTI-ROLLBACK.md) before considering integration.

Each verification has a bounded request size and in-process concurrency and
record limits. These do not prevent slow-client, connection, or repeated-invalid-
token exhaustion: apply ingress rate, connection, body-read and request time
limits. The supplied WSGI server is a fixture server, not a hardened production
service. Keep authoritative host configuration and clock protected and ensure
JWKS/API availability; failures deny. Do not rely on a host-local evidence cache
to bind GitHub's callback to an attempt or to freeze mutable authorization state.
