# Proposed independent journal service fixture

This is a reviewable proposal, not a deployment or a qualified control. The
operator must select a dedicated account and Region and verify the account's
administrator inventory, existing network and service permissions before
deploying. No resources have been created. Do not use this fixture for a
release operation. The release App private key remains a GitHub environment
secret and is not copied to AWS.

## Resources and trust boundary

Use a dedicated, disposable DynamoDB table in the selected Region with string `pk` and
`sk` keys, no global replicas, on-demand capacity, deletion protection, and
point-in-time recovery. Keep its AWS table ID, ARN, controller domain,
repository ID and independently generated incarnation pinned outside the
controller's local recovery domain. The adapter checks the identity at each
operation; table administration must prevent replacement or rollback between
those checks. Do not treat a restored table as a continuation merely because it
has the same name. Bootstrap the fixture once with an independently reviewed
conditional transaction; a missing or changed journal never self-initializes.

Place a regional API Gateway **REST** API with `AWS_IAM` on every method in
front of a pinned Lambda version. The regional endpoint is reachable from the
local host and uses TLS and SigV4; a private REST API instead requires existing
VPC connectivity and an interface endpoint. Use an API resource policy and
separate identity policies for exact roles and method ARNs. Restrict the Lambda
resource policy to the API, account, stage, and expected route source ARNs. The
handler must reject unexpected API IDs, stages, methods and roles. Protect its
version, deployment process, code, runtime role and configuration from the
controller and recovery callers. The account and deployment administrators are
trusted participants; the account's separation from GitHub does not itself
establish independent administration.

Only the authority service's runtime role may obtain table data-plane write
permissions. Controller and recovery principals receive no `PutItem`,
`UpdateItem`, `DeleteItem`, `BatchWriteItem`, transaction, table-management,
`lambda:InvokeFunction`, function-update, `iam:PassRole`, or role-assumption
permission that bypasses the service. Deny unapproved access explicitly after
checking all identity, resource, boundary, organization and session policies;
test the effective permissions with the real principals. Separate roles alone
are insufficient: an existing same-account principal's broad identity policy
can grant access even if a resource policy merely omits it. Explicitly exclude
every non-service principal from the relevant data and bypass paths, subject to
the separately reviewed administrator exceptions. Restrict the table
resource policy to the service role and separately controlled administrators,
while preserving independently reviewed break-glass access. An administrator
who can change the policy or assume the service role remains trusted. DynamoDB
also permits the account root to remove its resource policy despite an explicit
deny, so account root and policy administrators are within the trust boundary.
The target account's administrator inventory must be reviewed before use. DynamoDB
can restrict writes to transaction context but [does not enforce the specific
condition expressions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis-iam.html)
required by this protocol. Direct use of its write credentials can rewrite the
journal, even if versioned backups or an IAM policy are enabled.

## Methods and operation ordering

Implement these service methods; the repository does not yet contain this HTTP
service, authenticated transport or its policies. The separate experimental
service core supports current-head reads and server-constructed reservations;
it always denies recovery and does not authenticate AWS IAM:

| Method | Authorized caller | Server-side behavior |
| --- | --- | --- |
| `GET /v1/history` | Controller or recovery principal | Read and validate the complete current journal against pinned identity. Return only nonsecret records; an unavailable, incomplete, changed or untrusted history fails closed. |
| `POST /v1/intents` | Controller principal | Decode the current history, require the current head to be settled, validate the target and repository against trusted configuration, and atomically append only the next intent. The action role cannot submit a settled record, arbitrary journal entry, or recovery evidence. |
| `POST /v1/recoveries` | Separate recovery principal | Require the exact current intent, independently verified quiescence, outcome and snapshot provenance, then append only its bound settlement and evidence digest using the current revision. The controller cannot invoke this method. |

The service, not the client, constructs the next record and calls the DynamoDB
transaction adapter. It validates the entire canonical history and exact
transition before append. A conditional conflict, timeout, lost response,
missing metadata or unverified identity does not authorize a side effect or a
retry. All preflight observations and modeled GitHub effects must participate in
the same authority and exclusive boundary. The current prototype keeps every
intent active until independently reviewed recovery, including successful
preflight reads; this makes the current workflow operationally impractical.

The recovery API must not infer that the old process and its outbound request
have stopped merely from an unlocked file or expired token. The signed
`recovery_attestation.py` statement authenticates a claim, but does not prove
the report, remote settlement, clock, independent storage, or snapshot. A
separate verifier must inspect authenticated external evidence and establish
those facts before invoking settlement. Preserve nonsecret report contents
outside the journal; a digest cannot reconstruct them. Generic append or
caller-provided arbitrary next-state APIs must not be exposed to either caller.

The current journal adapter and verifier are experimental and unwired. A real
service must additionally authenticate caller identity, protect enrollment and
the authority configuration, validate requests and outcomes, prevent bypass via
direct client calls, and implement the exclusion and recovery operations. An
ordinary role's signature or owner assertion alone is not evidence that a
callback was or was not applied. The fixture recovery service must remain
deny-only until a separately qualified verifier establishes the outcome,
quiescence and snapshot provenance; a signed statement parser alone cannot
authorize settlement.

## Durability, restore and qualification

DynamoDB conditional transactions provide concurrency control, not immutable
storage. Protect the table, IAM roles, API policies and deployment path from
deletion, rollback and privileged modification. Keep a separate independently
protected continuity witness and retained history if administrative rollback is
in scope; the implementation does not currently provide either. DynamoDB
[backups can contain only part of a recent transaction](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html),
so a restored backup or export is not proof of the latest journal. Fail closed
on replacement, failover, incomplete history or lost continuity until an
independently reviewed recovery establishes the complete history. A hash chain
cannot establish that the current head is fresh.

After service implementation and authorization to provision, use fixture-only
IDs and inert nonsecret records to exercise: distinct action and recovery roles;
direct table and direct Lambda invocation denials; invalid or stale transitions;
contended intents; missing/reordered pages; lost transaction and recovery
responses; unavailable authority; process crash; old or partially restored
local databases; expired or mismatched recovery statements; and a delayed
request that remains unresolved. Verify that identity or permission failures
cannot send a GitHub callback. Destroy disposable resources only after preserving
the test evidence; do not enable immutable retention that would prevent agreed
fixture cleanup. This test can qualify only observed journal service behavior,
not attempt binding or the independent GitHub authorization fence.

## Cost and prerequisites

Before provisioning, calculate an estimate for the selected account and Region
using its actual volume and current AWS prices. Costs include DynamoDB reads,
transactional writes, storage and backups; API Gateway requests; Lambda
requests and duration; CloudWatch logs; and any KMS, network or data-transfer
charges. A private API adds interface endpoint hourly and data-processing
charges. AWS lists pricing for [DynamoDB](https://aws.amazon.com/dynamodb/pricing/),
[API Gateway](https://aws.amazon.com/api-gateway/pricing/),
[Lambda](https://aws.amazon.com/lambda/pricing/) and
[PrivateLink](https://aws.amazon.com/privatelink/pricing/); free-tier
eligibility and account-specific rates must not be assumed.

A user with appropriate AWS administration access must separately authorize and
provide the provisioning path after the implementation, policy review, actual
account identity and fixture cost are concrete. No sign-in, role elevation,
resource creation or secret movement is performed by this proposal.
