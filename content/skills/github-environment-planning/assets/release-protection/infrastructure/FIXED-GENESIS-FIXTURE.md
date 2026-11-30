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
client and proxy. This template does not enforce synchronous-only invocation:
same-account identities with broad Lambda permissions may invoke it, including
asynchronously. Lambda can queue and retry asynchronous events, and reserved
concurrency zero does not prove queued requests have drained. **This blocks
production qualification** until effective invocation policies exclude all asynchronous
callers and preexisting queued work is independently excluded; omitting event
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

In one live synthetic fixture, the deployed package digest, table ID, role ID,
disabled state and absence of event-source mappings were checked before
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
