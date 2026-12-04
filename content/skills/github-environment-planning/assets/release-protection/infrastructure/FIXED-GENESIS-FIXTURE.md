# Synthetic fixed-genesis fixture

This is a reviewable test fixture, not a deployed admission or recovery
service. It contains no GitHub ingress, webhook, credential, release key or real
repository data. The initializer's domain, incarnation, repository ID and
snapshot are synthetic constants; do not change them to real values or point
this stack at an existing journal. The release App key stays in the GitHub
environment secret.

The stack creates a dedicated table, function and execution role. It starts
with function reserved concurrency zero and a separate false code-level enable
flag. Build the local source-only artifact
with `python3 build_genesis_fixture_package.py NEW_PRIVATE_ZIP`; record its
SHA-256 and inspect its members. Store it in an independently protected,
versioned fixture bucket, specify the exact object version, and compare the
actual Lambda CodeSha256 with the locally recorded digest after deployment.
The managed Lambda runtime and SDK, dependencies, TLS and endpoint are trusted;
verify their provenance and no-retry behavior separately.

The table ID is assigned by AWS only after table creation: deploy disabled using
a placeholder UUID, independently obtain and compare the new table ARN and ID,
then pin that ID in a reviewed stack update. Keep it disabled until the exact
function code/configuration, role ID, trust policy, table policy, effective
permissions and all invocation paths are independently reviewed. The template
is a proposal, not evidence that any permission or administrator boundary is
effective. In particular, `lambda:SourceFunctionArn` is an unqualified function
ARN, not a code or role incarnation. Cross-check the real service's effective
policies; IAM simulation alone has differed from live source-function behavior.

An explicitly reviewed set of AWS administrators must protect the account,
CloudFormation, role trust and policy, `iam:PassRole`, Lambda code and
configuration, invocation permission, table identity and resource policy,
backups, restoration, deletion and all alternative data/control-plane writers.
The table policy and source-function condition are defense in depth: role or
function replacement, administrative changes or a privileged recovery can
bypass them. DynamoDB is not anti-rollback storage. Neither this stack nor a
successful read proves that these trusted administrators or their credentials
are isolated. Do not enable any journal ingress on the basis of this fixture.

For a future approved live test, use only an empty disposable fixture, allow
only a reviewed synchronous invocation with `{}`, and disable retries at every
client and proxy. The current initializer additionally requires a public marker
in the Lambda-provided client context: the base64 encoding of
`{"custom":{"purpose":"issue-868-fixture-synchronous-v1"}}`. AWS documents
that its Invoke API passes client context only for synchronous invocations.
An event payload containing a marker does not supply the runtime context. This
gate assumes AWS supplies an authentic context to the deployed code; it does
not authenticate the caller, exclude other event sources, cancel in-flight
synchronous requests, prove a queue drained, or protect code or configuration.
Any principal that can invoke synchronously can copy the public marker. Test
the context's actual shape and gate behavior before relying on this defense.
See the [Invoke API](https://docs.aws.amazon.com/lambda/latest/api/API_Invoke.html)
and [Python context object](https://docs.aws.amazon.com/lambda/latest/dg/python-context.html).

This template does not prevent asynchronous invocation:
same-account identities with broad Lambda permissions may invoke it, including
asynchronously. Lambda can queue and retry asynchronous events, and reserved
concurrency zero does not prove queued requests have drained. **This blocks
production qualification** until effective invocation policies exclude all
asynchronous callers and preexisting queued work is independently excluded; omitting event
sources and APIs does not establish either condition. Review the AWS
[identity-based invocation permissions](https://docs.aws.amazon.com/lambda/latest/dg/access-control-identity-based.html)
and [asynchronous retry behavior](https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-error-handling.html).
Do not install event sources, asynchronous invokes or an API.
The function issues one conditional two-item transaction per invocation and
verifies the pinned table, an atomic pair and complete current history. The
SDK may add a transaction idempotency token. A successful current observation
is not evidence of provenance, no rollback, administrative exclusion, or that a
lost earlier response did not commit. Any exception, missing result, timeout,
unexpected response, retry count or identity mismatch is ambiguous and blocks
further use; do not automatically retry or reinitialize.

After a test, disable the function first and preserve nonsecret evidence.
Confirm the account, stack and physical resource identities before cleanup.
The table has deletion protection and a retain policy: removing it requires
explicitly disabling protection and deleting only this disposable table after
review. The stack does not create the artifact bucket; delete only the exact
fixture object versions and any separately created fixture bucket. Verify stack,
role, function, log group, table and artifact cleanup; do not touch unrelated
resources or recovery history. The template disables PITR for this disposable
fixture, and must not be applied to an existing or production table.

Before the client-context gate was added, one live synthetic fixture checked
the deployed package digest, table ID, role ID, disabled state and absence of
event-source mappings before
activation. The deployment principal was explicitly denied a direct table
write, and a separate read-only principal was explicitly denied invocation by
the installed function resource policy. One synchronous invocation reported
that the exact synthetic genesis was observed. The function then had its
concurrency set to zero; the stack, table, function, role, log group, package
version and bucket were removed, and no system backup was found for the table.

The genesis observation came from the initializer itself. The test did not
independently read the table, prove which invocation won, drain a potential
asynchronous queue, enumerate all administrative paths, or establish journal
anti-rollback. It did not use a GitHub callback or release credential and does
not qualify ingress, recovery or production authorization controls.

A subsequent disposable fixture used a separately authenticated reader role
and a temporary table policy exception for reads; writes by that reader and
its direct invocation of the initializer were denied. Before enrollment the
reader saw the pinned table empty. After one synchronous fixture invocation,
the reader independently verified the exact two-row genesis using an atomic
transactional read, scanned the table with consistent reads and found no extra
rows, and rechecked the table identity. The initializer was disabled before
that observation. The separate stack, table, function, role, log group, exact
artifact version and bucket were removed; no matching system backup was found.

The reader implementation is `verify_synthetic_genesis.py`. Its full-table
scan is not a snapshot, and the fixture does not establish quiescence or
independent administration. A current read cannot prove which invocation
created the state, rule out an intervening privileged change, establish
anti-rollback, or qualify recovery or GitHub authorization controls.

A separate live Lambda fixture with no journal or table permissions reported
the public client-context marker for a synchronous invocation. It reported no
marker for one asynchronous invocation, even with the marker supplied in the
request header and event body. The fixture function, execution role and log
group were removed. This tests context transport in those invocations; it does
not prove queue drainage, caller identity, or the behavior of all event
sources. AWS documents that new asynchronous events submitted when reserved
concurrency is zero go to a configured failure destination or dead-letter
queue without retries; this does not show that older or in-flight events have
drained. See [asynchronous invocation records](https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-retain-records.html).

Another separate synthetic Lambda probe had only log-write and self-concurrency
read permissions, with no journal or release access. A synchronous invocation
began, an asynchronous event was accepted while it was running, and the
function's reserved concurrency was set to zero. The running invocation itself
reported seeing zero, then seeing concurrency restored to one, and completed.
The asynchronous event was not observed starting within the bounded observation
window; that result is inconclusive and does not prove whether it was dropped,
queued, or would have run later. The function was disabled and removed after a
bounded wait, along with its dedicated role and log group. No inference about
queue drainage, administrator isolation, GitHub callbacks, or recovery follows.
The fixture set function-error retries to zero; AWS may still retry throttling
or service errors until the configured event age expires. See [Lambda retry
behavior](https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-error-handling.html).

In a separate synthetic Lambda and SQS destination fixture, an event accepted
before concurrency was set to zero produced a failure record reporting
`RetriesExhausted`, HTTP 403 and an approximate invocation count of zero. An
event accepted during zero produced `ZeroReservedConcurrency`, also with an
approximate invocation count of zero. A separate role received both records.
With concurrency available, a deliberately invalid control event under the
same restrictive function policy likewise produced HTTP 403 and zero reported
invocations. After temporarily removing that policy on this inert function, a
second invalid control reached the handler and produced an unhandled function
error with one reported invocation. The policy was restored and the function
disabled; the fixture function, role, log group and queue were removed. This
comparison suggests the fixture policy affects asynchronous
dispatch; it does not identify the denied principal or independently establish
why the earlier event failed. These are individual observations, not proof of
queue drainage, authorization isolation, or GitHub callback behavior.

A later paired synthetic Lambda/SQS experiment used the same function code,
execution role, event shape and concurrency schedules with and without that
restrictive invocation policy. With no resource policy, an ordinary async
control succeeded; another event accepted while a synchronous invocation held
the only concurrency slot also succeeded after zero was set and concurrency
restored. Fixture logs placed that event's start after the held invocation
reported observing zero and restoration. Under the restrictive policy, the
corresponding control and held-slot cases each returned a `RetriesExhausted`
failure record with HTTP 403 and zero approximate invocations. A separate
reader received all four records. This comparison isolates the policy as a
fixture difference but does not identify the denied principal or establish
queue drainage, absence of duplicates, production authorization, or GitHub
callback behavior. The fixture function, role, queue and log group were removed.

Another fixture varied IAM conditions on the same synthetic function. The
original operator-excluding deny and partitions matching an existing principal
ARN, `aws:PrincipalIsAWSService=true`,
`aws:PrincipalServiceName=lambda.amazonaws.com`, and
`Principal.Service=lambda.amazonaws.com` each produced HTTP 403 failure
records with zero approximate invocations. The matching opposite or missing
key partitions succeeded. These observations identify the evaluated service
context as Lambda's service principal for this fixture; they do not reveal
the actual principal ARN, establish policy propagation for every request,
or prove that production queue draining or authorization is safe. The fixture
function, role, queue and log group were removed.
A separate single-region CloudTrail trail selected only Invoke data events for
that synthetic function. No matching event arrived during the bounded wait;
the trail and its bucket were removed. The missing record does not prove that
no dispatch or authorization occurred. [AWS documents](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/tutorial-trail-logs.html)
that trail delivery timing is not guaranteed.
