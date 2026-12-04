# GitHub App host

`app_host.py` supplies a WSGI webhook ingress and a separate worker around the
release-protection policy core. It is a library for a trusted deployment, not
an independently provisioned GitHub App or proof that a deployment is safe.
It does not supply an operation verifier, admission fence, or authorization
change control. A host missing any of them never mints an installation token
or sends an approval callback.

Construct `WebhookHost` from protected, operator-managed configuration. Supply
`policy.Config`, the webhook secret as bytes, a `Store` pointing at a private
persistent SQLite file, and a zero-argument client factory that calls
`installation_client(config, app_id, private_key_path, permissions,
policy_app_id=..., release_app_id=..., release_installation_id=...)`. Supply
only independently reviewed operation-verifier, admission-fence, and
authorization-change-control functions.
The policy App and key must be distinct from the release App and its environment
secret. App installation must be limited to the configured repository.

The optional `GitHubClient.list_attempt_jobs` reader additionally requires
`graph_github.py` and `graph_evidence.py` alongside the host modules. The host
can be imported without these optional files; calling the reader when either
is unavailable fails closed. The receipt verifier must still independently
validate the returned jobs and signed evidence as described in OPERATIONS.md.

`host_runner.py` is a runnable TLS WSGI and worker entrypoint for fixtures and
controlled single-host installations. It requires an operator-installed Python
module whose `build_controls(policy_config)` returns the qualified operation
verifier, independently enforced admission-fence factory, independently
enforced authorization-change-control factory, and independently protected
token-lifecycle authority factory, in that order. Existing three-control
bundles fail closed and must migrate. There is no
default control module. A missing module or missing callable prevents startup.
The standard-library WSGI server is intended for fixtures; use a qualified
production WSGI server for a production deployment.

The settings JSON has this shape, with the numeric values replaced by the
reviewed repository, App, installation and environment IDs:

```json
{
  "policy": {
    "owner": "example", "repo": "project", "repository_id": 101,
    "installation_id": 201, "default_branch": "main",
    "environment_name": "release", "environment_id": 301,
    "opt_in_name": "REPO_INIT_RELEASE_ENABLED",
    "rules": [{"workflow_id": 401, "path": ".github/workflows/release-proposal.yml", "event": "push", "operation": "bootstrap"}]
  },
  "policy_app_id": 501, "release_app_id": 502,
  "release_installation_id": 202,
  "permissions": {"deployments": "write", "actions": "read", "actions_variables": "read", "contents": "read"}
}
```

Add the reviewed workflow rules and required additional read permissions for
the selected RC and stable operations. Store this file and the controls module
where only the host operator can change them. Supply file paths to the runner:

```sh
python3 host_runner.py --config /secure/settings.json \
  --webhook-secret-file /secure/webhook-secret --private-key-file /secure/policy-app.pem \
  --database /secure/state/deliveries.sqlite --tls-cert-file /secure/server.crt \
  --tls-key-file /secure/server.key --controls-module trusted_release_controls \
  --bind 127.0.0.1 --port 8443
```

The webhook secret file must contain the exact secret bytes, with no added
newline. The process exits nonzero if the worker unexpectedly stops. A worker
that was interrupted during a delivery requires the reconciliation below.

The `app_id` JWT issuer must be the numeric policy App ID as a string and must
match the integer `policy_app_id`. The client generates a short-lived RS256 App
JWT using the `openssl` binary,
checks the App and installation identities through GitHub, and requires both
to differ from the release App and its installation. It exchanges the JWT for
an installation token restricted to the configured numeric
repository ID and requested permissions. Request `deployments: write`,
`actions: read`, and `actions_variables: read` (shown as Variables read in
GitHub's App settings). The graph reader also needs `contents: read` to fetch
workflow bytes, plus only the additional read scopes
required by qualified policy. Other write scopes are rejected. The token
response must confirm the expected repository and exactly the requested
permissions, allowing only GitHub's implicit `metadata: read` as an extra
scope. The token and private key are never logged or persisted by the host.
After the callback attempt, the host revokes that exact returned installation
token with GitHub's `DELETE /installation/token` and requires HTTP 204. This
occurs while the delivery is claimed and, when configured, while the cooperating
sequencer is reserved. A usable returned token is also revoked when its returned
scope fails validation. Failed or ambiguous revocation prevents completion and
requires reconciliation; an earlier policy failure remains the primary error.
The admission and authorization fence contexts exit before token revocation.
The mandatory outer `token_authority(target)` must therefore reserve a durable,
independently protected repository-wide barrier **before** the factory can
issue a token and retain it through those contexts, token revocation, lost
responses, process crashes, and subsequent independently verified settlement.
The immutable target tuple is `(repository_id, installation_id, environment_id,
run_id, delivery_id, sha256_of_webhook_body)`. Different installations and
deliveries for the same repository must share the barrier; target identity is
not a per-delivery lock. The context yields an object whose `confirm(target)`
returns literal `True` only while that exact reservation is still held. The
host checks it before issuance, before policy processing, immediately before
each POST through the guarded client, after revocation and after context exit.
The authority must support confirming the still-quarantined reservation after
exit. These are samples, not an atomic GitHub fence; a post-exit check cannot
prevent a broken provider releasing the barrier before that check. The provider
must durably reserve before returning
from `__enter__`, quarantine ambiguous acquisition and issuance (including a
token issued but its response lost), and preserve the barrier on errors,
suppression, exit or process loss. A lost or uncertain handle cannot become
valid again; replacing or replaying it requires separately authorized recovery.
Successful exit and HTTP 204 do not prove token or request drainage and must
not clear the reservation. Only separately authorized recovery with proof of
settlement and writer/request drainage may release it. An unqualified callback
that claims `True`, a local lock, or the optional cooperating sequencer is not
such an authority. No authority implementation is supplied or qualified here.
This interface does not establish attempt binding or exclude direct writers.
The operator's trusted verifier and controls must not bypass the guarded client
or issue their own effects. Calling the lower-level `policy.approve` directly
does not acquire this lifecycle authority and cannot establish this ordering.
The separate preflight reader token is not covered by this authority and still
requires independently durable quarantine and settlement before activation.
If issuance fails or its response is lost or malformed, the host may not have a
usable token to revoke even though GitHub may have issued one. A crash can also
prevent revocation. Such cases require investigation and remain blocked; never
assume the token was revoked. HTTP 204 does not prove earlier in-flight requests
drained or exclude third-party writers. This lifecycle is not a qualified
admission or authorization-change fence.
The optional preflight graph reader uses a separately configured App and
installation with read-only accepted grants, rather than the policy App's
deployment-write token. Its token is revoked before evidence is retained or a
protected job is pinned. Older preflight host versions used the policy App
token without settling it in that path: stop and independently investigate and
drain previously issued tokens and requests before any upgrade. A lost issuance
or revocation response remains uncertain, and separate reader identity alone
does not prove exclusion of other Apps, installations, or private-key holders.
See [preflight configuration and migration](PREFLIGHT.md).
Store the private key and webhook
secret in the deployment's secret manager and restrict access to the host
identity. Rotate them according to the operator's incident process.

The API client accepts only normalized relative paths and HTTPS origins. It
rejects redirects so credentials cannot be forwarded to another host. Configure
`api_origin` and all repository, App, environment, branch, and workflow identities
from trusted server-side configuration, never from webhook input. Use the system
TLS trust store and ensure outbound DNS and certificate validation are reliable.

Serve the `WebhookHost` WSGI callable only on `/webhook` through an HTTPS WSGI
server. A trusted ingress may terminate TLS if it sets `wsgi.url_scheme` to
`https` and prevents clients from reaching the backend directly. The library
does not trust an `X-Forwarded-Proto` header. It verifies the signature and
request before persisting a bounded payload, then returns 202 once queued.
Delivery IDs and signed-body digests are deduplicated durably. The
`X-GitHub-Delivery` and event headers are not signed by GitHub; routing remains
constrained by the verified body and the policy's expected event and action.
Collision checks cannot authenticate a delivery ID or bind a callback to an
attempt.
The host acknowledges a duplicate only when its delivery ID, stored body,
signature, event, and parsed target all match. A different delivery ID with an
already recorded body is a conflict too: the new ID has not been recorded. For
any ID or digest conflict, the host returns 503 without changing the existing
record. An operator must investigate the rejected delivery. The conflict does
not create a quarantine record or stop a delivery already queued for processing.
An otherwise identical replay re-signed after a webhook-secret rotation also
returns 503; operators must investigate it rather than assume equivalence.
An authenticated GitHub `ping` receives a successful response without being
queued or triggering a policy callback. Invalid signatures are rejected.

Run a separate worker which calls `host.process_one()` until it returns `False`,
then sleeps briefly before polling again. Run the worker continuously; WSGI
request threads do not process queued deliveries. A worker claims each delivery
before any API write and does not automatically retry interrupted, denied, or
ambiguous callbacks. A callback response other than GitHub's documented HTTP
204 is treated as uncertain, even if it is another 2xx response. A `processing`,
`needs_reconciliation`, or `awaiting_reconciliation` record requires an
operator to inspect GitHub's actual pending decision and reconcile it before any
redelivery or replacement. GitHub callback success followed by a lost response
must never be treated as permission to approve another attempt.

The queue reserves `(repository_id, run_id)` when a delivery is claimed. Any
`processing`, `needs_reconciliation`, `awaiting_reconciliation`, or legacy
`completed` record blocks all new claims in this store, including other runs,
because the policy token is repository-scoped. Claim and reservation occur in
one SQLite transaction, and a crash leaves the barrier in place. Even after a
successful callback and token revocation, the host records
`awaiting_reconciliation`: neither HTTP 204 proves that an earlier request has
drained. A trusted operator may call `Store.reconcile(delivery_id)` for an
`awaiting_reconciliation`, `needs_reconciliation`, or legacy `completed` record
only after independently establishing its outcome and any required request or
token drain. The `reconciled` record remains a permanent run tombstone, allowing
other runs while blocking later deliveries for that same run.

Before upgrading, stop and independently drain all old workers and inspect
legacy `completed` records: no automatic migration assumes their tokens or
requests were settled. Unknown token issuance, token lifetime, a lost response,
or an in-flight request can make reconciliation unsafe; leave the barrier in
place if the necessary evidence is unavailable. An interrupted `processing`
record may still belong to an active worker and cannot be reconciled by that
method: stop all workers and investigate before any offline state repair. This
local gate does not exclude direct writers, bind callbacks to attempts, or prove
that remote requests have drained; independent controls remain mandatory.

Before a claim or online reconciliation, the store rejects unknown or null
delivery statuses and malformed non-null targets. Targets must be canonical
JSON arrays of two positive integer IDs with no extra whitespace, at most 128
characters. Legacy null targets retain their global quarantine and require
offline review. A malformed record stops the worker and requires offline
investigation; it is not repaired automatically. This validation cannot detect
an attacker or restore process replacing a target with a different valid
encoding, and does not protect the database against rollback or valid rewrites.

The queue has no independent anti-rollback anchor. Restoring an older valid
database snapshot can erase a delivery, its uncertain reservation, or its
permanent run tombstone even though the schema is valid. Protect persistent
state against rollback and require independently reviewed offline recovery
before using a restored or replacement database. If the prior callback outcome
or affected run cannot be established, keep the host blocked.
See [anti-rollback and recovery](ANTI-ROLLBACK.md) for the required independent
boundary and the experimental, unwired checkpoint protocol.

Normal `Store(path)` startup never creates or adopts a database. For a truly
new installation, after independently reviewing that no earlier queue or
recovery files exist, an operator must explicitly call
`Store.initialize_fresh_offline(path, operator_attests_new_and_reviewed=True)`
before starting the runner. A missing, empty, partial, or unmarked database is
not silently initialized on restart; preserve it for offline investigation.

Every pre-upgrade database requires offline review before explicit adoption,
including an empty database or valid-target `reconciled` records. Stop all old
workers, preserve the database and independently establish all callback and
token outcomes, token lifetimes, and required remote request drains. After that
review, a trusted operator may call
`Store.adopt_legacy_offline(path, operator_attests_stopped_and_drained=True)`.
This assertion records operator intent; neither the method nor the marker proves
drain, excludes old workers or other writers, or establishes independent
authority. Adoption checks the supported legacy schema, attempts to hold the
local callback lock and commits the marker atomically without settling or
discarding records. A busy lock blocks adoption but an available lock is not
proof that all old workers or remote requests are drained. The schema and
marker are checked again in each queue-state transaction; no startup path
silently adopts a legacy store.

Older rows with no stored run identity remain unknown-target records after
adoption and block all claims until independently reviewed offline repair. Never
discard a completed or reconciled tombstone just to restore throughput. If a
target, callback outcome or required drain cannot be established, keep the
host blocked. Do not infer an attempt from a pending-environments response or
clear an unknown callback solely because its HTTP response was lost. The local
reservation is not a GitHub admission fence or authorization-change control.

`Store` uses SQLite transactions as a durable queue and an exclusive,
database-wide callback lock in a separate database file, so a slow callback
does not block webhook ingestion. Both files must be on a private persistent
local filesystem and accessible only to one host machine. The parent directory
must be owned by the host user and not group- or world-writable, and its
ancestors must be protected against replacement. Explicit initialization creates
files with mode 0600; group- or world-accessible files are rejected. Store pins
the database and callback-lock device/inode at construction and rechecks them on
open, with no symlink-following fallback. SQLite subsequently reopens by path,
so this does not close the pathname race or detect a valid older store restored
before startup. A trusted private directory and independent anti-rollback
authority remain necessary. Multiple worker
processes on that host coordinate through SQLite, but the optional preflight
evidence and its pins are process-local: when preflight is enabled, ingress and
worker must share one process and evidence instance. A local SQLite lock is not a
distributed lock and is not the independent admission fence. Do not run this
host on multiple machines or on a filesystem without reliable SQLite locking.
For a multi-host deployment, replace `Store` with a durable transactional queue
and lock with equivalent crash and replay semantics before activation.

The optional [cooperating-writer sequencer](WRITER-SEQUENCER.md) wraps the
complete policy authorization and callback in a durable, single-host ordering
barrier shared with other cooperating actions. Configure its canonical database
path separately from the delivery queue and App key. It does not control direct
GitHub writes or satisfy either mandatory independent fence; a busy or uncertain
barrier quarantines the claimed delivery rather than automatically retrying.

The separately enforced fence must prevent the GitHub run/environment callback
from approving a different deployment attempt, including across reruns and
replays. A database lock or another API read cannot do that. The operation
verifier must independently validate GitHub's current operation-specific state,
protection and source evidence. Qualify the verifier and both independent
controls against a real GitHub App
and disposable protected environment before enabling release-key access. The
provided local tests use fake policy dependencies and do not establish this
fence, real GitHub App permissions, webhook ref formatting, or live activation.

## Authorization changes and callback recovery

An attempt fence alone does not keep authorization evidence current. An
operator must define and qualify how authorization changes are ordered against
approvals. Identify every mutable input used by the selected operation,
including the repository opt-in, branch and PR state, reviews, stage and
release evidence, App installation, and environment and branch protections.
For a serialized control, all permitted writers and automation for those inputs
must participate in the same independently enforced control; a host mutex or
an assertion that a lease exists does not constrain a GitHub writer. Account
for GitHub-initiated changes and external evidence revocation as well. Explicitly
identify administrators and other principals who can change or bypass the
controls, and include their conduct in the trust assumptions. If any relevant
writer can make an unordered change, this control is not qualified.

The optional [writer drift observer](WRITER-INVENTORY.md) compares supported
owner-visible repository facts against a reviewed manifest. Its incomplete
account, platform, and concurrent-change coverage is always reported as
unknown; it cannot exclude writers or satisfy the authorization fence.

The host requires the separate `authorization_fence` interface described in
the [policy core](README.md). Its context begins before policy snapshots and
remains active through callback processing. It must preserve enforcement when
the callback result is uncertain or the process crashes; exiting a Python
context or checking `confirm` does not itself provide that property. No such
control is shipped or qualified by this host.

Choose the guarantee before implementing the control. For **no new approvals
after revocation completes**, order the revocation against callback acceptance
and specify how already accepted approvals are handled. A callback can have
been accepted even when its response is lost. Do not declare revocation complete,
release the control, or retry an ambiguous callback as though it failed until
the uncertainty is resolved under the chosen guarantee. A crash must preserve
that uncertainty; do not rely on an expiring process-local lock to release it.
The host records interrupted and ambiguous deliveries for reconciliation, but
it does not enforce this change control or prove which attempt was approved.

In a disposable repository test, the first policy snapshot read the real opt-in
variable as `true`; changing it to `false` before the second snapshot caused a
denial without a callback. Run, deployment, verifier, lock, and fence data were
mocked in that test. It exercises the reread, not revocation after the final
check or an independently enforced authorization control.

In another disposable-repository test, a separate GitHub CLI process changed
the real opt-in variable from `true` to `false` while the host's SQLite
callback lock was held; the changed value was visible before that lock was
released. No callback was sent. This directly demonstrates that the local lock
does not restrict GitHub-side writers.
GitHub's [organization repository role permissions](https://docs.github.com/en/organizations/managing-user-access-to-your-organizations-repositories/managing-repository-roles/repository-roles-for-an-organization#permissions-for-each-role)
also grant built-in Write, Maintain, and Admin roles the ability to update
Actions variables. A controller's limited token scopes alone cannot establish
exclusive control over those other principals.

For **no secret access after revocation completes**, an approval response alone
is not enough: an already approved job may still be queued for a runner. The
operator must independently establish and enforce the ordering through secret
handoff for every affected job, or choose a weaker guarantee. GitHub documents
that a job can access environment secrets after it is sent to a runner. Once
the plaintext key has been handed to a runner, this host cannot recall it;
stopping later key use requires a separate credential and token incident
response. An in-job check can gate cooperative use but cannot undo key delivery.
Neither the serialization control nor the secret-handoff guarantee is
implemented or qualified here. Keep release activation blocked until the
required controls and their crash and bypass behavior are independently proven.

See GitHub's [deployment environment semantics](https://docs.github.com/en/actions/concepts/workflows-and-actions/deployment-environments),
[custom protection callback API](https://docs.github.com/en/rest/actions/workflow-runs#review-custom-deployment-protection-rules-for-a-workflow-run),
and [App private-key management](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/managing-private-keys-for-github-apps).

One candidate for narrowing the attempt race is a GitHub-evaluated job-level
condition that permits the protected job only on run attempt 1; a retry would
require a new workflow run. This is not a qualified fence. It depends on GitHub
re-evaluating the condition before environment admission for every rerun type,
and on independently verifying the exact executed workflow graph contains only
one possible job targeting the environment. A pending-environment count does
not prove that uniqueness. Dynamic environment names, matrices, and reusable
workflows require particular scrutiny; mutable or unverified graph components
cannot support this invariant. Even a proven attempt guard does not prevent
opt-in, operation evidence, or environment protections from changing between
the final check and callback.

In the public disposable fixture, an inert single-job workflow with the
attempt-1 condition waited on the custom rule on its first attempt. After
cancellation, [full](https://github.com/aRustyDev/issue-868-protection-fixture/actions/runs/46229732082),
[failed-only](https://github.com/aRustyDev/issue-868-protection-fixture/actions/runs/46229738594),
and [specific-job](https://github.com/aRustyDev/issue-868-protection-fixture/actions/runs/46229744458)
reruns each skipped that job on attempt 2, ran no steps, and had no pending
environment. No approval callback was sent. These observations cover that
fixture, not other workflow graphs or a delayed callback crossing attempts.

In a separate [two-job fixture](https://github.com/aRustyDev/issue-868-protection-fixture/actions/runs/46324516749),
the unprivileged upstream job completed while the guarded release job waited.
GitHub rejected a request to rerun that completed upstream job at that time.
This is one observed workflow and does not establish a platform guarantee for
other graphs, rerun paths, or an in-flight callback.

A [matrix fixture](https://github.com/aRustyDev/issue-868-protection-fixture/actions/runs/46332020659)
placed two guarded jobs on the same environment. GitHub reported one pending
environment but sent separate deployment requests for both jobs, with the same
run-level callback endpoint. A single pending-environment entry therefore does
not establish that only one job can receive an approval.

In a separate [disposable run](https://github.com/aRustyDev/issue-868-protection-fixture/actions/runs/46232603783)
without the attempt-1 guard, a canceled attempt and its later rerun produced
different deployment IDs but the same run and callback endpoint. A human then
sent the run/environment approval matching the earlier request while the later
attempt was pending; GitHub returned 204, recorded an approval by the fixture
App, and ran the later attempt. The request contains no attempt selector, so it
is indistinguishable from an approval prepared for the later deployment. This
demonstrates the observed ambiguity, not a guarantee about network races or
other workflow configurations.

An unprivileged preflight's verified GitHub OIDC `workflow_sha` claim may help
bind evidence to workflow bytes, but it must also be bound to the same
repository, run, and attempt and to the complete graph GitHub executes. Neither
that evidence provider nor the first-attempt restriction is qualified here.
The isolated [graph evidence checker](GRAPH.md) provides binding checks but
requires trusted adapters and independent graph review. The optional
[preflight ingress](PREFLIGHT.md) connects those adapters to host operation
checks; it does not provide either independent fence.

GitHub recommends acknowledging webhook deliveries within ten seconds. This
host persists before acknowledging and does its network work in the worker.
Monitor queue age and reconciliation state and protect stored webhook metadata.
The host does not create environments, enable a protection rule, or deploy
itself.
