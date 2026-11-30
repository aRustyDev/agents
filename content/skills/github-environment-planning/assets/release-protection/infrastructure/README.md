# Disabled AWS journal fixture templates

These files are an experimental, **disabled fixture**, not a production
admission or authorization control. Do not use release keys or real release
operations. Offline checks and read-only CloudFormation template validation
have passed.
A trusted account administrator controls
stack changes, table replacement, policy administration, code deployment and
break-glass recovery.
See [administrator isolation](ADMINISTRATOR-ISOLATION.md) for the required
inventory and evidence; role names alone do not establish independent control.

`journal-foundation.json` defines one on-demand DynamoDB table with point-in-time
recovery, deletion protection, and a resource-policy deny for non-service data
principals. The service role name is a parameter and must be unique and protected
from recreation. The table has `Retain` deletion policies: deleting the stack
will not remove the table or stop its storage charges. Explicitly inspect,
disable deletion protection and delete the disposable table after preserving the
fixture evidence. The table ID is not a CloudFormation return attribute and must
be independently obtained and pinned before any service configuration. Do not
bootstrap or restore it automatically.

The table policy's deny list is not a proven complete inventory. In particular,
AWS documents `BulkPutItems` on a table and `StartBulkOperation` on a distinct
bulk-operation resource. The example denies the former to every principal,
including the service role, but does not enforce the latter on that separate
resource. Review all data-plane, import, backup,
replication and control-plane paths against current AWS documentation and the
account's effective policies before deployment. Root and policy administrators
can replace or remove controls and remain trusted. The resource policy has not
been tested against AWS, including the recently documented bulk action.

`journal-runtime-disabled.json` takes the table ARN and independently verified
table ID, reviewed synthetic IDs, role ARNs and IAM role unique IDs, plus an
explicit S3 object version for a separately reviewed package. It defines only
`GET /v1/head`, `GET /v1/history` and `POST /v1/intents` with `AWS_IAM`; there is
no recovery route. The endpoint is disabled, Lambda reserved concurrency is
zero and the configured handler always denies. None of those defaults is an
activation switch. A real fixture requires a separately reviewed change and
independent confirmation of every boundary below. The IAM role permits only
transaction-enclosed item writes to the pinned table, but transactions can
still be unconditional: the role and its deployment must remain trusted.

The runtime role's identity policy allows DynamoDB access only from the pinned
unqualified function ARN and explicitly denies table operations when
`lambda:SourceFunctionArn` is absent or different. This can limit use of the
role by another Lambda, but does not establish that credentials from the pinned
function cannot be reused. AWS documents the condition for
[identity policies and SCPs, not resource policies](https://docs.aws.amazon.com/lambda/latest/dg/permissions-source-function-arn.html).
The template does not establish that the condition is enforced in the account:
test it against the real function and a separate function using the same role.
Protect `iam:PassRole`, the role and its policies, function code and
configuration, function deletion and recreation, and administrators who can
change those protections. The same function ARN does not prove that its code
has not changed. Account root and authorized policy administrators remain trusted.

In a read-only IAM simulator exercise with synthetic ARNs, the proposed
table-scoped policy denied even the matching source-function context. Simpler
controls suggest a simulator handling difference for this context key with
resource-scoped requests, but the cause has not been established.

In a separate disposable live smoke test, two synthetic Lambda functions shared
one role and accessed an empty table. The function named in the source-function
condition successfully read and reached the deliberately impossible transaction
condition; the other function was denied both operations. The table remained
empty. The stack, functions, role, table and fixture log groups were deleted;
no system backup was found for that table. This establishes the observed
behavior for that fixture, not the cause of the simulator discrepancy or
isolation of the journal's production role, administrators, invocation path or
other data operations.

To build a local review artifact without uploading or overwriting an existing
file, run:

```sh
python3 build_fixture_package.py /private/tmp/journal-fixture-review.zip
```

The builder includes only the six explicitly named Python sources, uses fixed
ZIP metadata and prints both the SHA-256 hex digest and Lambda's base64
`CodeSha256` representation. Rebuild and compare the digest to check source
stability, then independently verify the exact uploaded object version and the
function's reported code digest before any activation. The archive includes an
alternative fixture handler as well as the hard-deny handler; selecting the
alternative requires a separate security review. It includes no credentials or
release App key. The code imports `boto3` lazily and the Lambda Python runtime
currently supplies it; this zip does not pin the runtime SDK or AWS-managed
runtime versions, which must be accounted for in any qualification.

The Lambda `AWS::Lambda::Permission` restricts its service grant to this API but
does **not** override broad same-account identity grants to invoke the function.
`lambda-invocation-policy.template.json` is a candidate full resource policy
for separate review and post-creation installation, not automatically applied
by either stack. It denies direct IAM invocations and unrelated service
principals, then allows only the expected API routes. Lambda's
[PutResourcePolicy](https://docs.aws.amazon.com/lambda/latest/api/API_PutResourcePolicy.html)
replaces the existing complete policy, including any CloudFormation-managed
`AddPermission` statement. Render exact account, function and API values,
independently review them, install and re-read the full policy, and verify live
that direct IAM calls fail and the intended API routes work. Establish policy
and role administration exclusions for all direct callers. Do not enable the
fixture based only on the presence of this example: IAM principal context keys,
source conditions, management permissions, account root, SCPs, boundaries,
session policies, resource policies and direct invocation must all be tested.

In one disposable foundation-only AWS test, the table was created with both
candidate deny statements. Synthetic `PutItem`, `GetItem`, `UpdateItem`, and
`DeleteItem` requests from the deployment principal were rejected with an
explicit resource-policy deny. The table and stack were then deleted and their
absence verified. Because point-in-time recovery was enabled, AWS created a
system backup on deletion; AWS rejected its manual deletion and will expire it
automatically after 35 days. The table held no application data. This did not
test the service role, bulk operations, other
principals, recovery, runtime ingress, or administrative bypass; it does not
qualify the table as a protected journal authority.

A safe trial also requires separate role assumptions, exact principal unique
IDs, independently protected current-head continuity, table lifecycle controls,
explicit trusted initialization, cost estimation, and a deployment and
cleanup plan. Recovery remains denied: a valid signed statement does not prove
GitHub callback settlement or old-request quiescence. Production GitHub-side
admission and authorization fences remain unqualified. The adapter and local
tests are not proof of effective IAM isolation or rollback resistance.
