# Release admission fence qualification

The release App key remains in the selected GitHub environment. The custom
protection App must protect that key before the environment-bound job starts.
GitHub's custom protection callback addresses a workflow run and an environment;
it does not carry a documented job, deployment, or attempt precondition.
GitHub makes environment secrets available to the job after its protection rules
pass and the job reaches a runner. A verification step inside the job therefore
cannot by itself prove that a different attempt never received the key.

A host mutex, an opt-in reread, and a final run-attempt lookup are useful for
coordination and stale-data detection. None can force GitHub to reject an
approval intended for an earlier attempt if the pending request changes between
that lookup and the callback. The policy requires an independent admission
fence for this interval and refuses approval when one is missing or unverified.
The `test_callback_race.py` fixture models this interleaving; it does not claim
that GitHub always applies a stale callback to the newer request.

## Candidate: disabling the workflow

GitHub documents that disabling a workflow prevents re-running the workflow or
its jobs while it is disabled and does not cancel existing runs. This could
reduce new rerun admissions while a protection request is evaluated. It is not
qualified as the required fence. The disable API requires `Actions: write`, and
principals with the required rights can re-enable the workflow. An attempt may
already have been admitted before the disable takes effect. GitHub's callback
still lacks an attempt-specific conditional, and the public API does not provide
a documented atomic binding of the signed webhook deployment to the pending job
and attempt. A disabled-state read is not an exclusive lease. The current policy
also requires an active workflow, so this candidate cannot be used as-is.

Before any owner adopts this candidate, independently demonstrate and document:

- Which identities can enable the workflow and how re-enablement is prevented
  throughout the complete callback interval, including operator and admin paths.
- How already accepted reruns and pending jobs are drained or bound to the
  originating signed request after the disable and before approval. Reject any
  case where the attempt/deployment binding cannot be established authoritatively.
- How the workflow remains disabled through the callback, how lost responses and
  concurrent requests are reconciled, and how it is safely restored without
  accidentally approving an unrelated request or interrupting necessary runs.
- How the expanded Actions-write permission is isolated from the release writer
  and audited, and how the selected protection and bypass policies are verified.

Keep release activation blocked if any of these properties cannot be proved.
An independently qualified mechanism may use a different design, but must
preserve the selected environment-secret custody and enforce the exact pending
request throughout the callback.

## Candidate: workflow execution protections

GitHub Actions policies can restrict the actors and events allowed to start
selected workflow files. A protected controller could use such a policy as one
part of a rerun restriction, with retries issued as new runs. This is not yet
an admission fence: GitHub documents exceptions for built-in processes, and its
policy documentation does not specify which actor is evaluated for a rerun.
The policy can also be changed by administrators and does not bind a callback
to an attempt or drain requests already accepted. Review effective inherited
policies and their administrators at skill runtime; do not assume that a
repository-level policy is the only applicable policy.

Use the [actor-policy qualification fixture](actor-policy-qualification.md) to
record the controls and the provider result.

Before relying on this candidate, test every allowed rerun route with both
allowed and disallowed triggering actors, including reruns of runs originally
started by an allowed actor. Independently establish how policy changes,
administrator bypass, exempt platform actors, and already accepted requests are
controlled throughout the approval interval. Keep activation blocked if the
result does not provide an enforceable attempt binding.

See [Governing execution of GitHub Actions workflows](https://docs.github.com/en/actions/how-tos/administer/control-workflow-execution)
and the [Actions policies API](https://docs.github.com/en/rest/actions/policies).

## Disposable qualification

Use a repository and App dedicated to testing. A disposable canary environment
secret may be used to detect access; do not print or upload the secret itself.
Record run IDs, attempt numbers, deployment IDs, webhook deliveries, timestamps,
workflow states, callback responses, and whether each job could access the
canary. Test at least the following:

1. Hold a verified attempt-1 callback, end its run, and start attempt 2 before
   releasing the old callback. Attempt 2 must not receive the canary as a result
   of attempt 1's approval.
2. Race a rerun accepted immediately before workflow disable, one requested
   after disable read-back, and a concurrent re-enable attempt. The fence must
   reject or safely reconcile every ambiguous admission and block re-enablement
   for the entire approval interval.
3. Race cancellation, a delayed webhook replay, a duplicate delivery, and a
   callback response lost after GitHub accepts it. No ambiguous request may
   produce an unauthorized approval or trigger an automatic retry.
4. Exercise an unrelated workflow naming the environment and the configured
   admin bypass paths. Neither may obtain the canary without independently
   verified authorization. Verify a valid bootstrap can still complete.

A passing fixture shows the observed behavior of that GitHub configuration.
It does not establish an atomic attempt-binding guarantee where GitHub does not
document one. Obtain an enforceable independent control and qualify it before
using the release key.

Sources: [Review custom deployment protection rules](https://docs.github.com/en/rest/actions/workflow-runs#review-custom-deployment-protection-rules-for-a-workflow-run), [Deployment environments](https://docs.github.com/en/actions/concepts/workflows-and-actions/deployment-environments), [Disabling and enabling a workflow](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows), [GitHub Support discussion of callback scope](https://github.com/orgs/community/discussions/207100), and the [approved environment plan](https://github.com/aRustyDev/agents/issues/845#issuecomment-7245993340).
