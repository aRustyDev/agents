# Synthetic journal fixture enrollment

This is a reviewable procedure for an isolated disposable fixture. It is not an
automatic deployment, an anti-rollback authority, or permission to use a real
release key, GitHub callback, repository, or authorization state. The helper
only prepares local nonsecret files. No helper command below calls AWS.

The temporary initializer procedure below is not qualified: a request accepted
before revocation may still finish later. The separate offline fixed-genesis
model explores a service-owned, identical conditional transaction that would
make delayed duplicates harmless after the exact genesis exists. It is not an
AWS implementation, and depends on independently excluding all other writers,
deletion, rollback, service-code changes and role misuse. Do not treat either
approach as ready to activate ingress.

`journal-fixture-prerequisites.json` creates a versioned private artifact bucket
and three separate roles trusted by an explicitly supplied operator role. Route
permissions are disabled by default, and the initializer has no permissions.
Verify the operator role belongs to the selected account and is an authorized
fixture administrator; the template does not prove this. The action and recovery
roles acquire only their exact fixture API method permissions when the same
prerequisites stack is deliberately updated with a verified API ID and enabled
routes. They have no table, Lambda invocation, or recovery-write permissions.
The same operator can assume all three roles, so these fixture roles do not
establish independently controlled production identities. Resolve and pin each
role's account and unique role ID; distinct ARN strings alone do not establish
distinct or persistent identities.
The versioned bucket is retained by stack deletion: delete the fixture object
versions and bucket explicitly after preserving evidence.

The table and runtime are separate stacks. Supply the uniquely generated runtime
role name to the foundation stack, then independently compare the resulting
table ARN and `DescribeTable` table ID with the pinned runtime parameters.
The runtime starts with a disabled endpoint, zero concurrency and hard-deny
handler. Validate the uploaded package's exact S3 object version and Lambda
code digest. Do not activate it solely because a stack was created.

For a new, empty fixture only, obtain the table's **current** resource-policy
document and revision ID. Record its original bytes and independently review
the exact role, table, domain, synthetic repository ID and initial snapshot
digest. Use an absolute path to an output directory that does not exist:

```sh
python3 prepare_fixture_enrollment.py \
  --table-arn "$FIXTURE_TABLE_ARN" --table-id "$FIXTURE_TABLE_ID" \
  --region "$FIXTURE_REGION" --incarnation "$FIXTURE_INCARNATION" \
  --domain "$FIXTURE_DOMAIN" --repository-id "$SYNTHETIC_REPOSITORY_ID" \
  --snapshot-digest "$FIXTURE_SNAPSHOT_DIGEST" \
  --runtime-role "$FIXTURE_RUNTIME_ROLE_ARN" \
  --initializer-role "$FIXTURE_INITIALIZER_ROLE_ARN" \
  --installed-policy "$SAVED_TABLE_POLICY_JSON" --output-directory "$NEW_PRIVATE_DIRECTORY"
```

The output comprises the exact baseline policy, a temporary policy that adds
only the initializer to the exception, a partition-scoped transaction-only
initializer identity policy, a conditional two-item genesis transaction, and
an intentionally impossible conditional transaction for a later denial check.
The initializer policy cannot require the genesis conditions: the operator and
temporary role are trusted for fixture enrollment. While permitted, the role can
issue other transactional puts in the same partition, including overwrites; the
policy does not enforce the two intended keys or their conditions. Protect the files and review
their reported SHA-256 digests. The helper refuses an unexpected policy, cross-
account roles, or reused role identity; it does not verify AWS state.

Keep the API disabled and all production controllers stopped throughout
enrollment. Attach the generated initializer identity policy to the exact fixture
role, then conditionally install the temporary table policy using the saved
revision ID. Review the installed identity and resource policies. Assume only
the fixture initializer role and execute the generated genesis transaction
once with SDK and proxy retries disabled. When using AWS CLI v2, explicitly set
`--cli-binary-format base64` and verify the committed binary bytes; a different
profile setting can change their interpretation. The transaction conditionally
inserts both genesis rows atomically; a timeout is ambiguous. Do not retry,
reinitialize, or select an older copy. Preserve the observed result for
independent investigation.

Immediately restore the exact original resource policy with the **temporary**
policy revision as `ExpectedRevisionId`. `PutResourcePolicy` and
`GetResourcePolicy` are eventually consistent: a successful response or one
read is not proof that every request path observes the restored policy. Keep
the API disabled. Re-read and compare the revision and policy, and while the
initializer still has its narrow identity permission, submit the generated
impossible transaction once. It can never write an item; a resource-policy
`AccessDenied` is distinct from a conditional failure. Delete the initializer
identity permission, confirm its removal, and retire its sessions and role.
Any timeout, unexpected success, inconsistent revision, conditional-failure
response, or other uncertain result blocks activation and requires independent
investigation. A single denial probe cannot by itself qualify global policy
propagation, retirement of in-flight transactions, administrative exclusion, or
immutable history. Independently establish that no initializer request can
still complete before treating the enrollment as closed.

Only after separately reviewing and installing the exact Lambda invocation
policy, verifying it denies direct invocation, confirming the API ID's account
and role IDs, and establishing effective IAM exclusion may a synthetic endpoint
be enabled. Use SigV4 with the fixture action and recovery roles to test exact
read/reserve/recovery boundaries; never treat API Gateway test-invoke as IAM
qualification. The current service denies recovery and has no qualified
verifier; the current GitHub dispatcher also denies live effects.

For cleanup, preserve nonsecret test evidence, disable the endpoint and stop
fixture invocations, remove the exact fixture stacks and role permissions, and
empty only the newly created versioned bucket. Verify each resource's account,
ARN and independently pinned identity before deletion. For the disposable
fixture table only, disable deletion protection and point-in-time recovery,
confirm their state, then delete the table and verify absence. Disabling PITR
irreversibly discards its recovery history; never apply this cleanup to an
existing or production table. AWS may retain a system backup if PITR is enabled
at deletion. Do not delete unrelated backups or modify account-wide policies.
