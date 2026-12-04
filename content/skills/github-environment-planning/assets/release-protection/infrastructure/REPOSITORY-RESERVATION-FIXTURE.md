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

### Install and verify invocation isolation

The stack creates two exact Gateway route grants. With the hard-deny handler
and zero concurrency still in place, an independently authorized administrator
can replace that policy using Lambda
[`PutResourcePolicy`](https://docs.aws.amazon.com/lambda/latest/api/API_PutResourcePolicy.html).
It supports explicit denies and replaces the entire policy on the selected
resource. Use it only on this dedicated fixture function after verifying the
current policy contains just the expected stack grants.

Fill all placeholders in `reservation-invocation-policy.template.json` using
the stack outputs and independently verified partition, region and account.
Review the rendered JSON, including the unqualified function ARN and both
exact `fixture` stage route ARNs. Save it to a new local file and set
`FIXTURE_LAMBDA_POLICY` to its path. Set `FIXTURE_FUNCTION_ARN` to the exact
unqualified function ARN from the stack outputs.

```sh
POLICY_DIRECTORY=$(mktemp -d "${TMPDIR:-/tmp}/issue868-policy.XXXXXX") && \
POLICY_BEFORE="$POLICY_DIRECTORY/before.json" && \
POLICY_AFTER="$POLICY_DIRECTORY/after.json" && \
POLICY_EXPECTED_NORMALIZED="$POLICY_DIRECTORY/expected-normalized.json" && \
POLICY_INSTALLED_NORMALIZED="$POLICY_DIRECTORY/installed-normalized.json" && \
aws lambda get-resource-policy --region "$FIXTURE_REGION" --output json --no-cli-pager \
  --resource-arn "$FIXTURE_FUNCTION_ARN" > "$POLICY_BEFORE" && \
jq -e '.Policy | fromjson' "$POLICY_BEFORE"
```

Review the two existing grants and the rendered replacement before applying
the change. Use the saved resource policy revision as the precondition.

```sh
REVISION=$(jq -er '.RevisionId | strings | select(test("^[0-9a-f]{8}-([0-9a-f]{4}-){3}[0-9a-f]{12}$"))' "$POLICY_BEFORE") && \
AWS_MAX_ATTEMPTS=1 aws lambda put-resource-policy --region "$FIXTURE_REGION" \
  --resource-arn "$FIXTURE_FUNCTION_ARN" --revision-id "$REVISION" \
  --policy "file://$FIXTURE_LAMBDA_POLICY" && \
aws lambda get-resource-policy --region "$FIXTURE_REGION" --output json --no-cli-pager \
  --resource-arn "$FIXTURE_FUNCTION_ARN" > "$POLICY_AFTER" && \
jq -Se 'select(type == "object")' "$FIXTURE_LAMBDA_POLICY" > "$POLICY_EXPECTED_NORMALIZED" && \
jq -Se '.Policy | fromjson | select(type == "object")' "$POLICY_AFTER" > "$POLICY_INSTALLED_NORMALIZED" && \
diff "$POLICY_EXPECTED_NORMALIZED" "$POLICY_INSTALLED_NORMALIZED"
```

Record the installed policy revision. If the write is uncertain, read back
the current policy and revision and investigate before making another write.
Stop if the policy differs or any step fails. Recheck the full policy after
each stack update and before enabling access to the fixture.

Test that IAM principals with an otherwise applicable invocation grant are
explicitly denied direct invocation, including any qualified versions and
aliases. Use `aws lambda invoke --invocation-type DryRun` with the exact
function ARN. Require an authorization denial and treat throttling as
inconclusive. Verify exclusion of alternate service sources and unknown Gateway
paths, and that no other event sources or function URLs exist. Use
independently administered account or organization controls where necessary.
Verify that action and recovery callers only hold their intended execute-api
permissions and cannot change the policy, code, role or table. Keep the
default-disabled stack if an exclusion is unverified.

Only after this independent review, change `EnableFixture` to `true` in the
parameter file and redeploy the runtime stack with the command above. Wait for
the stack update to complete and verify the full Lambda policy again. If
verification fails, set `EnableFixture=false` and redeploy immediately to
restore the hard-deny handler and zero concurrency. Verify both settings before
investigating the policy. When the policy verification passes, explicitly create
a new deployment of the `fixture` stage using the API ID from the runtime stack
output:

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

## Disposable deployment evidence

On 2026-12-04 the reservation artifact from commit
`45813b5705c5073114725b434fd4ed16818a4219` was deployed to a fresh fixture
stack in `us-east-1`. The versioned S3 object and Lambda reported the same
SHA-256 digest, `aawDGkCpBJfIau012mEm7Qt9KcsfBCcX7xMTIE7BUUY=` in base64.
Lambda configuration revision `676e4ddb-f1ac-42a5-b941-94d05c23fcaf` used the
hard-deny handler and zero concurrency. The journal table was active with
deletion protection, and the API's default endpoint was disabled.

The tester received 204 from the non-executing direct-invocation authorization
check before replacing the policy. The read-back policy at revision
`f9c4b62c-e86b-45f7-8321-a81c4ae483cd` matched the reviewed document. The
same tester then received explicit resource-policy authorization denials for
the unqualified function and `$LATEST`. There were no published versions,
aliases, event-source mappings, or function URLs. The disabled Gateway status
path returned 403. Both caller placeholder roles had deny-only trust.

The fixture remains disabled. These observations cover the tested
`lambda:InvokeFunction` paths. Activation still requires checking alternative
invocation actions, including the separately authorized deprecated
[`InvokeAsync`](https://docs.aws.amazon.com/service-authorization/latest/reference/list_lambda.html),
and qualifying the independent administrator, witness and recovery boundaries.
There was no journal enrollment, active reservation, GitHub effect, or live
recovery in this deployment.
