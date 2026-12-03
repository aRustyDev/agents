# Independent release protection policy core

This is a Python policy core for a separately installed GitHub App custom
`deployment_protection_rule` on the release environment. The companion
[host library](HOST.md) provides webhook ingress, GitHub App authentication and
a single-host durable worker. The operator must separately provision the App,
qualified operation verifier, independent admission fence, and independent
authorization-change control. Until those
components are implemented and qualified, release activation remains blocked.

The host must receive the untouched webhook bytes and the GitHub event and
`X-Hub-Signature-256` headers over HTTPS. Call `approve(config, raw_body,
signature, event, secret, github, verify_operation, lock, fence,
authorization_fence)` with a secret read
from the host's protected configuration, never a request parameter. This
lower-level function does not acquire the host's mandatory token-lifecycle
authority; calling it alone cannot qualify a release. The core
checks HMAC before parsing, pins the configured repository and installation,
accepts only a `requested` event for the configured environment and protected
default ref, and validates the callback URL against the configured HTTPS API
origin and exact repository/run endpoint. It never fetches the URL supplied by
the webhook. GitHub permits a null `deployment` and does not clearly guarantee
the top-level `ref` format across all events. This core rejects a missing
deployment ID and accepts the configured default branch's full or bare name.
The signed original is retained as `webhook_ref`: a bare name is ambiguous
between a branch and a tag and must be independently bound to the exact
historical branch by the operation verifier. In the absence of that proof it
must fail closed. Verify actual signed deliveries before activation.

Configure numeric repository, installation and environment IDs; the real
repository-level opt-in name; and an allowlist of `WorkflowRule` entries. Each
entry binds a numeric workflow ID, canonical `.github/workflows/<name>.yml`
path, event, and exactly one operation (`bootstrap`, `rc_update`, or
`stable_publish`). Workflow IDs and operations must be unique. Bootstrap and
stable publication require `push`; RC update requires `workflow_run`. Configure the rule and its
host outside the protected repository workflow inputs. Never accept allowlist,
operation, repository, or verifier choices from the webhook sender.

`github` must be a trusted GitHub REST client with `get(path)` returning decoded
JSON and `post(path, body)` returning only after a successful response. It must
bind every relative path to the configured API origin and use an installation
token minted for exactly the configured App installation and repository. Grant
only Deployments write for this rule and Actions, Variables, and other required
read permissions. Restrict redirect handling so the token cannot be forwarded
to another host. Fail on HTTP, JSON, or permission errors. The implementation
providing the client, token, and App identity is an activation prerequisite.

The policy re-reads repository identity and default branch, the exact
repository variable, environment ID, pending environments, deployment, current
run, run attempt, and workflow identity. It only accepts the literal string
`true` from the repository variable endpoint. It selects the operation from the
workflow allowlist and checks the workflow, event, repo, head repository,
ref, and SHA. It takes two fresh snapshots and calls `verify_operation` before
and after them. It sends an approval only after both snapshots match and both
independent checks return the Boolean `True`. A malformed or unreadable
request, verifier failure, changed attempt, revoked opt-in, missing pending
environment, or callback error blocks approval. A callback failure must not be
silently retried: reconcile the actual pending decision before retrying.

`fence(snapshot, github)` is mandatory. It must yield an independently
enforced admission fence and keep it held until the callback returns. The
yielded object's `confirm(snapshot, github)` must prove the fence still binds
the exact repository, App, environment, run, attempt, deployment, workflow,
and operation. The core checks it twice, including immediately before the
callback. The fence must prevent a changed or replayed attempt from being
approved between the final check and callback, or make GitHub reject a callback
whose binding changes. A local mutex, another API read, or a Boolean assertion
from the request does not establish this guarantee. Qualify the independent
mechanism against reruns, cancellation, replay, and administrative bypass. If
the guarantee cannot be proven, return failure and keep release disabled. This
core ships no production fence implementation.

`authorization_fence(request, github)` is mandatory and independent of the
attempt fence. It must return a context manager that enforces ordering of all
relevant authorization changes before the first snapshot until callback
settlement, including across failures and uncertain responses. Its yielded
object must expose `confirm(snapshot, github)` and return the Boolean `True`
only while that independently enforced control applies. A Boolean assertion,
local lock, or fake is not a qualified control; the external mechanism must
constrain every relevant writer and preserve uncertainty through reconciliation.
The core ships no production authorization-change control.

The host additionally requires an independently protected repository-wide
token-lifecycle authority, acquired before issuing the policy App token and
retained through revocation and independently verified recovery. See
[HOST.md](HOST.md) for its binding, uncertainty and drainage contract. The
repository supplies no qualified implementation; the interface and local
sequencer do not exclude direct GitHub writers or qualify an admission fence.

Opt-in, branch and PR state, release evidence, and
protections can change after the final read. A host-local lock cannot constrain
other GitHub writers. The operator must define whether revocation stops new
approvals or also prevents subsequent secret delivery, and account for accepted
callbacks with lost responses, crashes, administrators, and any key already
delivered to a runner. The required control is not supplied by this core; see
the [authorization change and recovery contract](HOST.md#authorization-changes-and-callback-recovery).

`verify_operation(snapshot, github)` is mandatory trusted code maintained by
the environment and release owners. It must independently confirm:

- the custom protection rule is installed, enabled, non-bypassable, and bound
  to the exact App/environment, including required reviewer and ref policies;
- the signed request's deployment is the current pending deployment for the
  exact run **attempt**, App installation, workflow and environment; the
  GitHub webhook itself does not carry an attempt, and the pending-environments
  endpoint alone does not prove this binding;
- when `webhook_ref` is bare, authenticated historical evidence proves its
  exact source was the configured branch for this repository, workflow, run,
  attempt, event, SHA and deployment; a current branch name or tag lookup is
  insufficient;
- the workflow revision is authorized and its operation's evidence matches the
  current repository and source. Bootstrap verifies the eligible protected
  push and configured App. RC update verifies the trusted observer, App-authored
  PR, signatures, origin/ref and current head. Stable publication verifies the
  reviewed exact squash SHA, candidate and squash stage success, matching asset
  inventory, tag protections, and immutable release prerequisites;
- all other activation requirements in the selected environment matrix are
  readable and satisfied. False, incomplete, stale, ambiguous, or unavailable
  evidence returns `False` or raises an error.

The returned request identity is context for authoritative lookups, not a
signed authorization and never a replacement for verification. In particular,
repository rules, PR signatures, provenance, and operation-specific receipts
are not verified by this core alone. The verifier must run under the policy App
identity, separate from the release App and its key-bearing workflow, and must
not execute code from the candidate revision. Missing, unsupported, or
unverifiable independent controls keep release activation blocked. The release
owner must also recheck mutable eligibility and opt-in after any approval or
queueing and immediately before using the key or making a target write.

`lock(key)` must return a durable, exclusive context manager keyed by
`(repository_id, run_id, environment_id)`, coordinating all hosts processing
requests that share a callback endpoint. It must not silently degrade to an
in-process lock in a distributed service. Its lifetime covers both validations
and the callback. The host should persist delivery state and reconcile GitHub
pending state on retries. The callback accepts a run and environment, not a
deployment or attempt, and is not an atomic compare-and-swap over this policy's
evidence. The host-side lock and independent fence address different races;
the worker's later recheck is still required before credential use or a write.

Run the local policy tests with
`python3 -m unittest discover -s content/skills/github-environment-planning/tests -p test_release_protection.py -v`.
Tests use a fake API client, lock, and fences; they do not qualify the actual
GitHub App, verifier, fence, provider identity, protections, replay handling,
or live callback.
Verify those in a disposable repository before activating the rule. In
particular exercise a separate default-branch workflow requesting the key, a
first bootstrap, stale and wrong-origin RC requests, revoked opt-in, mismatched
run attempts, unverified signatures, and a failed squash-stage handoff.

References: [GitHub protection webhooks](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/create-custom-protection-rules), [webhook validation](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries), [custom rule callback and pending deployments](https://docs.github.com/en/rest/actions/workflow-runs), and [approved environment design](https://github.com/aRustyDev/agents/issues/845#issuecomment-7245993340).
