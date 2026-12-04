# Deploy the disposable authority runtime

Use a dedicated fixture stack and leave the reservation-only stack disabled.
Record the reviewed package's SHA-256 digest and uploaded S3 object version.
Create a stack using `authority-runtime.yaml`, the three artifact pins, an
isolated function name and execution role name, and the two fixture caller
role ARNs. Deny-only placeholder roles are sufficient while the stack is
disabled. Leave `EnableFixture` at its default false.

Read back the Lambda digest, revision, handler, zero reserved concurrency and
disablement of the execute-api endpoint. In this mode API Gateway has six
configured routes and no Lambda invoke grant. The execution role has log
access only. Save the exact API ID and function ARN from the stack outputs.

## Invocation boundary

Run `prepare_authority_invocation_policy.py --function-arn "$FUNCTION_ARN" --api-id "$API_ID"`
and save the resulting policy. Review the exact account, stage, methods and paths.
While the handler and endpoint are disabled, install the complete policy on the
dedicated function with `aws lambda put-resource-policy`. Read the existing
policy first. Use its exact revision as a precondition when present. On a fresh
function, verify that there is no existing policy and protect the installation
from competing policy writers. On a timeout or uncertain reply, read back
before taking another action. Compare the whole returned policy and save its
revision. See the [reservation policy procedure](REPOSITORY-RESERVATION-FIXTURE.md#install-and-verify-invocation-isolation)
for the AWS commands and negative checks.

Establish the effective invocation boundary for the exact deployment. Include
any aliases or published versions, alternative invocation actions such as
`InvokeAsync`, other event sources, function URLs, and administrative mutation
of IAM, Lambda, and the API. Use explicitly denied authorization results
instead of a concurrency throttle when testing the controls. Keep the stack
disabled if an invocation path remains unverified.

## Activation inputs

The maintainer must select the disposable GitHub repository, reviewed workflow,
caller identities and controlled test window. Enroll separate journal and
independent witness stores. Independently qualify the published verifier,
retained report store, and accountable operators. Supply the dedicated
fixture installation credentials through the reviewed Secrets Manager
version. Set `FixtureManifest` to the canonical nonsecret manifest consumed
by the runtime bootstrap. Use the corresponding exact provider ARNs or prefix
in the stack parameters. The stack role must also be admitted by any
cross-account and key policies on those resources. The stage only accepts
TLS. Authentication for the two public intake methods is enforced by the
pinned GitHub OIDC and webhook HMAC validators inside the runtime. The four
`/v1` routes enforce IAM at Gateway and revalidate the stable caller role in
the runtime.

After those checks, set `EnableFixture=true` and verify the handler,
configuration, provider policy, invoke policy and caller role pins. Explicitly
redeploy the API with `aws apigateway create-deployment --rest-api-id "$API_ID" --stage-name fixture`.
Confirm the new stage deployment and run signed status and negative route
checks before admitting fixture GitHub requests. Require a known enrolled head
from status. For any failed check, deploy `EnableFixture=false` immediately
and redeploy the API stage. Verify zero concurrency, disabled handler, no
provider grants and 403 from the disabled endpoint before investigating.

## Verified dormant deployment

On 2026-12-04 the full runtime from staging commit `e6200b34b9b8ee577c7c091989444a03df379289`
was deployed in `us-east-1`. Lambda reported configuration revision
`a3568a96-bd30-417b-8029-773b2bcc788b` and the expected base64 SHA-256
`IiZOcQmHittnfwL/HmtYCxcp9i9Qk9ZaUti6zgqyDSY=`. The configured handler
was `fixture_runtime_ingress.lambda_handler`, reserved concurrency was zero,
and the execution role had only the fixture log policy.

Read-back showed all six configured API routes and the disabled default
endpoint. The exact Lambda invocation policy was installed and read back at
revision `d6d5c8bb-4483-4cb0-80e1-6b8c21d65031`. The pre-policy direct
invocation authorization check returned 204. Afterwards, the unqualified
function and `$LATEST` returned explicit resource-policy denials. The status
and preflight endpoints returned 403. A separate credential-free function
using managed Python 3.12.16 successfully ran `/usr/bin/openssl version`.

This deployment verifies the tested disabled configuration and invocation
paths. It awaits maintainer selection and independent qualification of the
external providers and GitHub fixture before activation.
