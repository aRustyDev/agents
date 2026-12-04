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
