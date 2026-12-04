# Disposable bootstrap fixture

This fixture observes one custom deployment protection request in
`aRustyDev/issue-868-disposable-bootstrap` (repository ID `1483001534`). Its
only branch is the pinned default branch `main`, and its environment is the
literal `release`. It is not a release authorization service. The evaluator
is read-only: it neither issues a deployment-write token nor sends an approval
or rejection callback. A human separately decides whether to act on a request;
an evaluator result is evidence for that decision, not permission to approve.
Do not use this fixture for a real release or treat a successful run as
qualification of the production operation verifier or either independent
fence.

## Fixture preparation

1. Use the disposable repository and IDs above. Configure the repository-level
   Actions variable `ISSUE868_BOOTSTRAP_OPT_IN` to the exact value `true`.
   Confirm the repository's default branch is `main` and that the literal
   `release` environment and its custom protection rule are the intended
   disposable resources. Verify default-branch protection and the environment's
   branch restriction, with administrator bypass disabled. Set the rule App's
   webhook URL to the evaluator's HTTPS `/webhook` endpoint.
2. Use three distinct fixture-only GitHub Apps and installations, scoped to
   this repository. The graph reader installation has exactly Actions read,
   Contents read and mandatory Metadata read. The snapshot reader installation
   has exactly Actions read, Actions variables read, Deployments read and
   mandatory Metadata read. The separate rule App is installed for the custom
   protection rule; pin its App and installation IDs and configure its webhook
   secret for authentication. Its private key is never placed on the evaluator.
   Independently inspect the installations, grants, administrators and key
   custody before use. Do not use a release App or release key.
3. Create an arbitrary opaque, nonempty inert environment secret named
   `ISSUE868_BOOTSTRAP_CANARY` in the disposable `release` environment. Ensure
   the same name does not exist at repository or organization scope. The canary
   only tests that a nonempty value is available: on success it prints the
   fixed marker `issue-868-bootstrap-canary-present`, never the secret value.
4. Copy the reviewed workflow template to
   `.github/workflows/issue-868-bootstrap.yml`. Replace its reserved endpoint
   with the literal HTTPS `/preflight` endpoint before review; it is part of
   the reviewed bytes, not an input to a run. The endpoint accepts a raw GitHub
   OIDC token as `text/plain` and returns HTTP 202 on acceptance. The audience
   is `urn:arustydev:issue-868:bootstrap`. Restrict ingress, protect TLS and
   suppress request bodies, authorization headers and query strings in all
   proxies, logs and diagnostics. Never record the token or webhook secret.
5. A first push can register the workflow and fail safely while the evaluator
   lacks the final pins. Record the numeric workflow ID. Independently review
   and pin the exact benign next commit SHA and SHA-256 digest of its workflow
   bytes before that push. Configure the evaluator with those pins and the
   exact repository, branch, environment, workflow path, job names and App
   identities. The reviewed jobs are `Bootstrap preflight` and `Release canary`;
   only attempt 1 is in scope. Then push the pinned benign commit and observe
   the resulting request. Do not accept a changed workflow or commit merely
   because it has the same job names.

The OIDC preflight and webhook processing must share the evaluator's evidence
instance. Keep the reader keys, webhook secret, host configuration and clock
under the fixture operator's control. Use a trustworthy HTTPS endpoint and
working access to GitHub's fixed OIDC issuer and API; unavailable or ambiguous
evidence must fail closed. Restart loses process-local preflight evidence and
job pins. A lost token issuance or revocation response can leave token state
uncertain; investigate and settle it before retrying.

## Evaluator configuration and startup

Run the following from this directory, using private, operator-controlled
paths. The human-operated fixture service handles read-token issuance and
revocation using the provisioned reader keys. Initialize a new, reviewed queue
offline before starting the evaluator;
do not reuse a queue or an existing evidence output for another run.

```sh
python3 fixture_bootstrap_evaluator.py initialize-queue --database /absolute/private/queue.sqlite
python3 fixture_bootstrap_evaluator.py serve \
  --config /absolute/private/config.json \
  --webhook-secret-file /absolute/private/webhook-secret \
  --database /absolute/private/queue.sqlite \
  --tls-cert-file /absolute/private/tls-cert.pem \
  --tls-key-file /absolute/private/tls-key.pem
```

`serve` defaults to `--bind 127.0.0.1 --port 8443`; configure any external
ingress separately. The JSON configuration has exactly these fields:

```json
{
  "rule_app_id": 123,
  "rule_installation_id": 456,
  "protection_rule_id": 789,
  "environment_id": 101,
  "workflow_id": 102,
  "head_sha": "REPLACE_WITH_40_LOWERCASE_HEX_CHARACTERS",
  "workflow_sha256": "REPLACE_WITH_64_LOWERCASE_HEX_CHARACTERS",
  "graph_reader": {
    "app_id": 103,
    "installation_id": 104,
    "private_key_path": "/absolute/private/graph-reader.pem"
  },
  "snapshot_reader": {
    "app_id": 105,
    "installation_id": 106,
    "private_key_path": "/absolute/private/snapshot-reader.pem"
  }
}
```

Replace every example with independently verified fixture pins. IDs must be
positive integers, all three App IDs and all three installation IDs must be
distinct, and reader key paths must be canonical, existing, distinct files.
Both reader installations must be limited to the selected disposable
repository. The head SHA and workflow digest must be lowercase hexadecimal of
the indicated lengths. Protect this configuration and both reader keys.

## Evidence and interpretation

The evaluator authenticates the webhook, verifies the signed preflight token
and reviewed workflow bytes, and reads the current run, deployment, environment,
repository opt-in and attempt-specific jobs using the pinned read-only Apps.
The preflight and protected job identities must bind to the same pinned run,
attempt and commit. Inspect the resulting protected evidence and current
GitHub state before any separate human action. Preserve only necessary identity
and outcome evidence; exclude credentials, bearer tokens, webhook signatures,
raw bodies and the canary secret.

On a successful observation the evaluator writes
`<database>.bootstrap-evidence.json` with schema
`issue-868-disposable-bootstrap/v1`. It contains the repository, delivery,
deployment, run, attempt, head, workflow, environment and rule identities,
the workflow digest, `observed_at_unix`, and the four IDs from the same validated
graph observation: `preflight_job_id`, `preflight_check_run_id`,
`protected_job_id`, and `protected_check_run_id`. The evaluator takes one queue
claim and checks the live snapshot twice, including fresh graph evidence and
the exact repository opt-in. **The file alone is not a settled result:** it can
exist if filesystem or status settlement fails. Inspect the isolated queue and
require the matching delivery's status to be `awaiting_reconciliation` before
using the record as evidence. Any other or unavailable status requires
investigation; do not infer success or retry automatically.

These are time-bound observations. They do not freeze GitHub state, bind a
later callback atomically to the observed attempt, prove that no later job can
appear, establish independent administration, or replace an admission or
authorization fence. A callback or subsequent run outcome must be checked
separately; an ambiguous result is not evidence that a callback failed. Follow
the operator's reconciliation procedure before any retry. Clean up the
disposable environment, Apps, credentials and ingress under the operator's
separate authority when the experiment ends.
