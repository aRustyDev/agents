# Disposable AWS fixture bootstrap

For the final lost-response test on the disposable fixture, the protected
manifest can include `drop_opt_in_response_for_operation` set to one fresh
operation ID selected by the maintainer. Use it only after the known-outcome
rejection and variable update have been independently verified and settled.
The broker still sends the exact authorized variable PATCH once. On a valid
GitHub response it discards that response before recording the effect as
observed. Verify the changed value independently through GitHub, then read
authenticated status and submit a competing request to confirm the same
reservation is still held and unresolved. Keep the fixture held after this
test. The writer token may still be valid when the effect remains unresolved.
Verify drainage independently and never reuse the operation ID. This test
records a real GitHub PATCH and deliberate response loss at the authority
observation boundary. An omitted field keeps ordinary response handling.

The default `fixture_runtime_aws_bootstrap.lambda_handler` always denies. The separate `fixture_runtime_aws_bootstrap.fixture_lambda_handler` reads protected `ISSUE868_FIXTURE_MANIFEST` and `AWS_REGION`, parses canonical JSON, and builds single-attempt explicit-region DynamoDB, Secrets Manager, Lambda and S3 clients. It requires the independently reviewed `fixture_s3_retained_report.S3RetainedReportReader` module and a pre-enrolled independently protected witness; missing dependencies deny. Include that module in the runtime package when its separate change is merged. No table, witness, credential or report is initialized here.

The manifest requires `region`; `runtime_function_arn` (the exact invoked Lambda ARN, including its qualifier if used); `gateway` (`api_id`, `account_id`, `stage`); `repository` (`repository_id`, `owner`, `name`, `environment`, `variable`); `policy` (`installation_id`, `default_branch`, `environment_id`, `workflow_id`, `operation`); `graph` (`workflow_path`, `event`, `audience`, `preflight_job_name`, `reviewed_sha256`, `expected_job_names`); `apps` (four objects with `app_id`, `installation_id`, `role`); `journal` (`table_arn`, `table_id`, `incarnation`); `witness` (`table_arn`, `table_id`); `credentials` (`secret_arn`, `version_id`); `verifier` (`function_arn`); `report` (`bucket`, `key_prefix`, `owner_account_id`, `region`, `min_retention_seconds`); `roles` (`readers`, `reservers`, `recovery`, `operators`, `intake`); and nonempty `forbidden_app_ids`. The only optional field is `drop_opt_in_response_for_operation`. The enabled handler checks the actual Lambda context ARN against the manifest before creating providers. Account and region must match the Gateway and configured region. The manifest must fit Lambda's aggregate environment variable limit. Independently review and protect the manifest and forbidden production App IDs.

Secrets Manager must contain one exact version-pinned dedicated fixture-only JSON secret with `apps` mapping all four role names to objects containing `app_id` and `private_key_pem`, and `webhook_secret`. Never use the production release App key. The role IDs, private keys, JWTs and webhook secret must be separately provisioned and protected. Startup checks every RSA key with `/usr/bin/openssl rsa -check -noout`. GitHub App JWTs are signed by the same fixed executable using short-lived mode-0600 temporary key files that are removed after signing; confirm binary and writable temporary storage in the actual runtime. No credentials or report contents belong in the manifest or logs.

Independent account separation alone does not qualify the witness, external Lambda verifier, report retention or sender drainage. The maintainer must independently qualify IAM and administration boundaries, immutable report retention, Lambda version and report reader, invocation fencing, SDK behavior, recovery, and absence of bypass writers. Startup only composes and checks the existing journal; it does not establish those guarantees. This module provides no infrastructure deployment or cloud writes.
