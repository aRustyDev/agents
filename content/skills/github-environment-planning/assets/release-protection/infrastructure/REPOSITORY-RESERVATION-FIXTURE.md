# Repository reservation fixture

This slice is for an isolated synthetic repository only. It does not fence
GitHub writes, prove journal freshness after rollback, authorize side effects,
or provide release or settlement. A reservation never expires. A response or
status from this fixture is not permission to perform a GitHub write.

From this directory, build the deterministic archive without AWS access:

```sh
python3 build_reservation_package.py /tmp/reservation-fixture.zip
```

The command refuses to overwrite a file and prints both SHA-256 forms. Deploy
that exact archive to a Python Lambda fixture using handler
`experimental_repository_reservation.lambda_handler`; it always denies. The
separate `fixture_lambda_handler` is intentionally unsuitable for activation
until the direct-invocation and event-source exclusion in
[ADMINISTRATOR-ISOLATION.md](ADMINISTRATOR-ISOLATION.md) has been independently
established and tested. The existing runtime template's routes and environment
are for another service; do not point it at this handler unchanged.

For an independently reviewed fixture activation, configure a REST API with
AWS_IAM on exactly `POST /v1/reservations` and `GET /v1/reservations/status`,
Lambda proxy integration, the pinned stage and API ID. Pin the Lambda code,
configuration and account. Exclude direct Lambda invocation and all other event
sources for every caller and verify those exclusions; forged Lambda events can
otherwise impersonate Gateway. Provide these protected environment values:

- `ISSUE868_API_ID`, `ISSUE868_ACCOUNT_ID`, `ISSUE868_STAGE`, `ISSUE868_REGION`;
- `ISSUE868_READER_ROLE_IDS` and `ISSUE868_RESERVER_ROLE_IDS`, comma-separated
  stable IAM role IDs, with reservers a subset of readers;
- `ISSUE868_GITHUB_API_ORIGIN`, `ISSUE868_ALLOWED_ORIGINS` (exact HTTPS origins,
  comma-separated), `ISSUE868_REPOSITORY_ID` (positive numeric ID);
- `ISSUE868_TABLE_ARN`, `ISSUE868_TABLE_ID`, and 64-hex `ISSUE868_INCARNATION`.

Provision and protect the table and its sole runtime writer as described in
[FIXTURE-ENROLLMENT.md](FIXTURE-ENROLLMENT.md); its existing genesis helper is
for a different history and must not be used here. For a new empty partition,
calculate the domain with `domain_for_origin(origin)` and partition with
`DynamoJournal` configured with the exact pinned table, domain, incarnation and
repository ID. Calculate entry zero with `genesis_entry(origin, repository_id,
incarnation)`. A separately authorized initializer must atomically create the
`head` item with numeric `revision=1` and `entry#00000000000000000000` item
with binary `data` equal to those genesis bytes, each conditioned on both
keys being absent. Never reenroll after a lost or restored history. Remove and
verify initializer access and independently protect against rollback, table
replacement, administrative modification and unauthorized writers before
fixture use. No deployment or enrollment command is run by this package.

POST accepts canonical JSON with exactly `request_id` (16–128 ASCII letters,
digits, underscores or hyphens) and integer `expected_revision`. GET accepts
no body or query. Both return origin, repository ID, revision and reservation;
POST also returns `reserved`. A replay must use the same stable role ID, request
ID and original expected revision. A request that observes an existing
conflicting reservation returns `reserved: false`. An overlapping transaction
or an uncertain provider result returns a sanitized 503. Use status or replay
the exact original request to determine whether it committed. SDK retries are
disabled.

## Reproducible isolated deployment

Use a dedicated fixture account supplied by the operator, an independently
selected region, and a private versioned artifact bucket and key prefix. The
commands below require an authenticated administrator profile for that account;
verify `aws sts get-caller-identity` and the selected region first. No commands
are executed by the builder or enrollment helper. The role names and all IDs
must be unique to this fixture. Protect the administrator, stack, S3 version,
Lambda code/configuration, roles, table policy, and organization controls from
fixture callers. This process does not establish production isolation.

Build the package as above, upload it under the approved prefix, and record the
returned object version and printed digest. Deploy `journal-foundation.json`
with `RuntimeRoleName` set to a new dedicated role name, then record its table
ARN and the table ID returned by `describe-table`. Create a JSON CloudFormation
parameter file containing these exact entries for `reservation-runtime.json`:
`RuntimeRoleName`, `FunctionName`, `ArtifactBucket`, `ArtifactKey`,
`ArtifactVersion`, `JournalTableArn`, `JournalTableId`, `Incarnation`,
`RepositoryId`, `ActionRoleArn`, `RecoveryRoleArn`, `ReaderRoleIds`,
`ReserverRoleIds`, `Origin`, `AllowedOrigins`, and `EnableFixture=false`.
Role ARNs and unique role IDs must refer to the independently verified caller
roles, with reserver IDs a subset of reader IDs. `Origin` must be one exact
entry in `AllowedOrigins`. Supply no real release repository or credential.

```sh
aws cloudformation deploy --region "$FIXTURE_REGION" --stack-name "$FOUNDATION_STACK" \
  --template-file journal-foundation.json --parameter-overrides "RuntimeRoleName=$RUNTIME_ROLE_NAME"
aws cloudformation deploy --region "$FIXTURE_REGION" --stack-name "$RUNTIME_STACK" \
  --template-file reservation-runtime.json --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides $(jq -r '.[] | "\(.ParameterKey)=\(.ParameterValue)"' "$RUNTIME_PARAMETERS")
```

The runtime template creates only IAM-authenticated POST reservation and GET
status methods. It initially disables the API endpoint, sets concurrency to
zero, and selects the hard-deny handler. Verify the deployed code's Lambda
`CodeSha256` against the package digest and inspect the complete stack and
policies before proceeding.

Retrieve the current table resource-policy document and its revision, then
prepare enrollment locally (use a new private output directory):

```sh
python3 prepare_reservation_enrollment.py --origin "$FIXTURE_ORIGIN" \
  --table-arn "$FIXTURE_TABLE_ARN" --table-id "$FIXTURE_TABLE_ID" --region "$FIXTURE_REGION" \
  --incarnation "$FIXTURE_INCARNATION" --repository-id "$SYNTHETIC_REPOSITORY_ID" \
  --runtime-role "$FIXTURE_RUNTIME_ROLE_ARN" --initializer-role "$FIXTURE_INITIALIZER_ROLE_ARN" \
  --installed-policy "$SAVED_TABLE_POLICY_JSON" --output-directory "$NEW_PRIVATE_DIRECTORY"
```

Review the generated transaction, policy, and SHA-256 hashes. Follow the
conditional policy installation, single transaction, temporary access
revocation, and denial verification in [FIXTURE-ENROLLMENT.md](FIXTURE-ENROLLMENT.md),
using this helper's files in place of the other journal's files. The generated
transaction is the only enrollment transaction for this partition. On an
ambiguous response, investigate; never automatically retry or re-enroll.

Before activation, independently establish and test an effective deny for IAM
principals invoking the function directly, including qualified aliases and
versions, and exclusion of alternate service sources. Lambda's
`AddPermission` API only adds allow statements: the review model in
`reservation-invocation-policy.template.json` is **not** a deployable Lambda
resource policy and this stack does not install its Deny statements. Use
appropriate independently administered account/organization controls, verify
their actual effect with negative tests, and verify the only Lambda resource
allows are the two exact API Gateway route ARNs. Verify the caller identities
have only the intended execute-api permissions, no direct invocation, policy,
code, role or table administration, and that no other event sources or function
URLs exist. If any check is inconclusive, keep the default-disabled stack.
Only after this independent review, change `EnableFixture` to `true` in the
parameter file and redeploy the runtime stack with the command above. Wait for
the stack update to complete, then explicitly create a new deployment of the
`fixture` stage using the API ID from the runtime stack output:

```sh
aws apigateway create-deployment --region "$FIXTURE_REGION" \
  --rest-api-id "$FIXTURE_API_ID" --stage-name fixture
```

The stage redeployment is required: changing `DisableExecuteApiEndpoint` alone
does not immediately apply the endpoint setting. Confirm the stage points to the
new deployment and that a signed request reaches the intended handler. Run signed
AWS_IAM requests to the two exact routes and verify denied direct invocation and
unauthorized routes again. The reservation remains held until a separately
qualified settlement mechanism exists.


To disable the fixture, set `EnableFixture=false` and redeploy the runtime
stack first; wait for the update to complete and verify that the handler is
hard-deny and reserved concurrency is zero. Then run the same
`aws apigateway create-deployment` command above for the `fixture` stage to
apply the disabled execute-api endpoint setting. Verify that the stage points
to the new deployment and requests to the default endpoint receive 403. If
redeployment or verification fails, keep the hard-deny handler and zero
concurrency in place and treat endpoint disablement as unconfirmed. Repeat the
stage redeployment after every change to `EnableFixture`. AWS documents this
stage-update requirement in [Disable the default endpoint for REST APIs](https://docs.aws.amazon.com/apigateway/latest/developerguide/rest-api-disable-default-endpoint.html).
