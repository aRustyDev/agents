# Administrator isolation for the journal fixture

This is an evidence plan for a synthetic fixture, not a deployed guardrail or a
claim that any account satisfies it. Keep live ingress, GitHub callbacks, and
release operations disabled until an independently administered journal and
its entire recovery path have been qualified. The release App key remains a
GitHub environment secret and is not needed for these tests.

## Trust boundary

Identify who can control the AWS organization, account root, the account's IAM
and deployment services, and any external source of deployment credentials.
Those who can alter the controls below, their ancestors, or their administrators
are trusted unless a separately administered effective control excludes them.
An IAM permission boundary attached to a role does not protect itself from an
administrator able to replace or remove it. Likewise, a CloudFormation service
role can let a principal with stack-update access exercise that role's authority;
inspect existing service roles and indirect deployment paths, not just direct
API grants. AWS states that a user permitted to operate a stack can use its
existing service role even without `iam:PassRole`. Verify authority and
separation with the account owners; separate role names or sessions assumed by
the same operator are not independent control.

DynamoDB allows account root to delete a table resource policy even when that
policy explicitly denies root. An applicable Organizations service control
policy (SCP) may restrict a member-account root, but SCPs do not restrict the
organization management account or service-linked roles. Do not infer that an
SCP exists or is effective from an IAM simulation. Treat the administrators
who can alter an applicable SCP or move the account as trusted. Sources:
[DeleteResourcePolicy](https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_DeleteResourcePolicy.html),
[Organizations SCPs](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps.html),
and [CloudFormation service roles](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-iam-servicerole.html).

## Boundaries to verify

| Boundary | Required evidence before activation |
| --- | --- |
| Journal data | Exact table ARN and independently pinned TableId, current resource policy and revision, effective principal and session restrictions, and a reviewed inventory of data writes, bulk, replication, import, backup, restore, deletion, and policy operations. The approved journal service must be the only writer; identity policy action scope alone cannot require the intended transaction conditions. |
| Enrollment code | Reviewed fixed-genesis transaction is constructed inside a protected service with no caller-controlled transaction body or exposed writer credentials. Its deployed code, configuration, dependencies, execution role, trust policy and permissions must be protected. Verify exact code digest, published version and runtime mode, plus absence of other invoking paths. |
| Function routing | Exclude direct invocation of `$LATEST`, other versions and aliases, and unreviewed event sources. Protect changes to code, versions, aliases, invocation policies, URLs, triggers, layers, runtime and execution configuration, deletion and recreation. An immutable published version alone is insufficient: the DynamoDB source-function condition matches the **unqualified** function ARN, including other versions of that function. |
| Role delegation | Identify every principal and service able to assume or pass the writer role, change its trust, policies or boundary, update the function, or change any policy protecting these operations. Protect role deletion and recreation and compare role unique IDs, not only names or ARNs. Include deployment roles, existing stacks, CI, break-glass and delegated administrators. |
| Recovery and continuity | Pin the table identity and protect an independent current-head witness and recovery verifier. A restored table is a new table and its resource policy must be reapplied. Never select an older copy solely because its bytes or ARN appear valid. Require independently authorized recovery tied to the target table and current history, and retain immutable recovery evidence. |

AWS documents that [`lambda:SourceFunctionArn`](https://docs.aws.amazon.com/lambda/latest/dg/permissions-source-function-arn.html)
works in identity policies and SCPs, not resource policies, and cannot specify a
function version or alias. A [published Lambda version](https://docs.aws.amazon.com/lambda/latest/dg/configuration-versions.html)
freezes code and most configuration, but automatic runtime updates can still
change the runtime. Review the selected runtime-management mode and patching
responsibility. DynamoDB [restores to a new table](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-pitr-recovery-table-restore.html)
and requires reapplying resource policies.

Lambda [code signing](https://docs.aws.amazon.com/lambda/latest/dg/configuration-codesigning.html)
is a deployment-time control: `Enforce` can reject untrusted updates, but
attaching it does not replace existing unsigned code. Protect the attachment,
configuration, allowed publishers, signer permissions and indirect deployment
paths under the independently reviewed administrator boundary. Also protect
function configuration, layers, role trust and replacement. A signed artifact
alone does not establish that a current execution or recovery is authorized.

In one disposable negative-only fixture, Lambda accepted an `Enforce`
configuration naming a verified nonexistent synthetic publisher. Existing
unsigned code still ran, and an unsigned update was rejected with
`CodeVerificationFailedException`. The fixture administrator detached the
configuration; the unsigned update then succeeded and ran. The function,
role and signing configuration were removed. No Signer profile or signing job
was created. This does not test a successful signed deployment, signer custody,
independent administration, or the integrity of the existing unsigned code.

`experimental_signing_observation.py` is an unwired fixture-only reader. It
checks a separately supplied code digest, role IDs, signing configuration and
signature metadata across two observations and rejects unsigned code under an
attached `Enforce` configuration. It does not authenticate its clients or
pins, inspect effective IAM, fully inspect runtime and routing, verify signing
job status or custody, establish freshness, or authorize release or recovery.

In a separate disposable fixture, a scoped deployer role could update only the
synthetic function and read its exact signing configuration. Explicit denies
blocked that role's attempts to detach or attach the configuration and change
its policy; an unsigned update was rejected under `Enforce`. Before the read
grant was added, Lambda denied the update because it could not read the
signing configuration. After the fixture administrator detached the
configuration, the same deployer installed the unsigned update. The operator
could assume and administer the deployer, so this is a test of selected role
paths, not independent administrator isolation. The function, roles and
configuration were removed; no Signer profile or signing job was created.

The fixture's deny for Signer actions returned explicit denies in IAM
simulation for profile creation, job initiation, adding profile permissions,
cancellation and revocation. No real Signer action was tested; simulation
does not establish effective organization controls, cross-account grants or
signer custody. In particular, [`signer:PutSigningProfile`](https://docs.aws.amazon.com/service-authorization/latest/reference/list_signer.html)
has no resource type in the authorization reference, so a deny scoped only to
a single profile ARN does not cover profile creation. Review profile and
cross-account permissions, job initiation, revocation and indirect deployment
administration before trusting a signer boundary.

`experimental_signer_job_observation.py` is an unwired fixture-only reader for
pinned Signer profile and job metadata, including status, requester and expiry.
Its tests use fake clients; it does not inspect effective signing permissions,
prove custody, authenticate its pins or clock, bind a signed artifact to a
function, establish freshness, or authorize recovery. A separate local test
also demonstrates that an administrator can detach the configuration after
an observer's final read while the observer still returns a matching digest.

A further fixture used a scoped IAM role and an explicit-deny permissions
boundary against a verified nonexistent synthetic Signer profile. A role
session's profile read returned not-found while cancellation was explicitly
denied. The trusted fixture administrator removed the boundary; a subsequent
synthetic cancellation reached Signer's not-found response. After the
boundary was restored, cancellation was explicitly denied again. An earlier
post-removal control returned an unrecorded, inconclusive response. The profile
remained absent, and the role and boundary were removed. This tests those
specific calls and shows that an administrator able to remove the boundary is
inside the trust boundary; it does not test custody of a real signer or other
effective permissions.

`experimental_signer_source_observation.py` is an unwired fixture-only reader
that checks a Signer job's synthetic source bucket, object version and bounded
source bytes against separately supplied pins. Its tests use fake clients. It
does not verify the resulting signature or signed package, bind it to a running
function, establish source provenance or signer custody, or authorize release
or recovery.

In a separate synthetic role fixture, a managed boundary explicitly denied
`signer:AddProfilePermission` against a verified nonexistent profile. The
fixture administrator changed the boundary's default policy version without
changing its attached ARN; a later delegation request reached Signer's
not-found response. Restoring the original version again produced an explicit
deny. An earlier post-change response was unrecorded and inconclusive. The
role and boundary were removed, and no Signer profile or job was created. This
shows that the boundary's policy versions and their administrators must be
protected; it does not establish real signer custody.

`experimental_signer_output_observation.py` is an unwired fixture-only reader
that compares job output location and a separately pinned S3 version's bytes
with Lambda signing metadata and code digest. `DescribeSigningJob` does not
identify the output S3 version, so this check cannot prove the job produced
the pinned version. Its tests use fake clients; it does not independently
verify an AWS signature, authenticate custody or pins, establish freshness,
or authorize release or recovery. `experimental_fixture_signed_package.py`
tests a detached RSA signature over a separate synthetic ZIP format; it is not
the AWS Signer format and cannot verify an AWS-signed deployment package.

A real synthetic AWS Signer fixture created a one-day Lambda signing profile
and submitted one request from a scoped signer role. CloudTrail recorded an
access denial for the exact session, profile, source version, destination and
request token; the response reported that the S3 bucket was inaccessible.
The underlying permission gap was not identified. No signed artifact was
produced, so signed deployment, tamper rejection and live observer behavior
remain unqualified. The profile was canceled and fixture roles, configuration
and bucket were removed. AWS retains canceled profile and audit metadata under
its retention policies. The fixture did not establish independent signer
custody or effective administrator isolation.

A separate empty-bucket fixture recreated the signer role policy with a fresh
bucket. The role was denied `HeadBucket`, bucket location and bucket versioning
reads, then allowed all three after a temporary bucket-scoped policy granted
`s3:ListBucket`, `s3:GetBucketLocation` and `s3:GetBucketVersioning`. The
temporary policy, role and bucket were removed. Versioned-object permission
was simulated only; no object or Signer call was made. These results do not
identify Signer's internal check or prove that signing would succeed.

A subsequent approved fixture used the scoped bucket metadata permissions and
one new one-day Signer profile. The signer role read the exact source version
and wrote a temporary destination object before a single signing request; the
temporary version was removed. Signer reported the job succeeded. An operator
deployed the observed signed ZIP under `Enforce` and invoked synthetic code.
A separate reader matched the job, source version, selected output version,
digest and Lambda signing metadata against fixture-supplied pins. The
restricted deployer then installed that signed S3 version. It was explicitly
denied config detachment, config alteration and Signer reads. Unsigned and
altered ZIP updates returned `CodeVerificationFailed`, with the deployed
digest unchanged. These results demonstrate the observed fixture operations;
they do not independently verify the AWS signature, prove that Signer wrote
the selected S3 version, or establish freshness, signer custody or separate
administration. Both roles were controlled by the same operator. The profile
was canceled; the function, roles, config and bucket were removed and read
back as absent. The successful job and canceled profile remain under AWS
retention, as do applicable AWS audit records.

A further fixture used a scoped synthetic deployer role, an empty signer role
and a managed permissions boundary. With an identity allow for an exact
canceled fixture profile, the deployer was explicitly denied reading it and
assuming the signer role. It was also explicitly denied changing the signer
role trust, adding its inline policy and changing the boundary default version.
The trusted fixture administrator removed the boundary: the deployer then
assumed the empty signer role and read the canceled profile. After restoration
both calls were explicitly denied again. A first profile-read result was not
recorded; a later read without an identity allow was denied without isolating
the boundary. The fixture roles and boundary were removed and verified absent.
No Signer profile or job was changed. The same administrator controlled both
roles and the boundary, so this establishes neither independent custody nor
exclusion of other administrative or indirect paths.

A separate S3/SQS fixture wrote identical synthetic bytes twice to one versioned
key. The two object-created notifications matched the two version IDs and
their sequencer order; the second became latest while the first remained
readable by its pinned version. The queue policy granted the S3 service access
scoped to that bucket, but the trusted same-account fixture operator could
also send and receive a byte-identical copy of a captured event body through
its own IAM permissions. This demonstrates that the body alone does not
authenticate its publisher; it does not show access by an untrusted principal
or a bypass of a consumer that verifies sender metadata and protected state.
The bucket and queue were removed and verified absent. No Signer profile or
job was created or used; these events do not establish Signer-to-version
provenance, custody or administrative independence. A fake-client regression
also shows that separately pinned same-byte versions can both satisfy the
existing output observer without proving who wrote either version.

A separate unversioned S3/SQS fixture tested a narrower publisher control.
The same fixture operator first sent and received a queue message. After a
queue policy explicitly denied `sqs:SendMessage` to signed non-service
principals while allowing the S3 service from the exact fixture bucket and
account, a real S3 event arrived and the operator's attempt to send a copy of
that body was explicitly denied. The synthetic bucket and queue were removed
and verified absent. This tests the selected IAM principal and direct S3
delivery path only; it does not exclude other service principals, protect
policy administrators, authenticate prior events, prove Signer wrote a
version, or authorize release or recovery.

A further queue-administration fixture explicitly denied a scoped deployer's
same-policy `SetQueueAttributes` request, assumption of a synthetic queue
administrator role, changes to its own boundary and trust, and a no-op
boundary default-version change. The trusted operator removed the boundary;
the direct queue update succeeded and the deployer obtained an admin session
that could perform the same update. After the boundary was restored, new
direct updates and new admin-role assumptions were explicitly denied, while
the already issued admin session still performed the update. This shows that
restoring the caller's boundary did not revoke that tested downstream role
session; it does not establish a general drain guarantee. The admin role's
policy and all fixture roles, boundary and queue were removed and verified
absent. A first admin-role assumption after boundary removal was explicitly
denied before IAM propagation; the positive control followed a separate
definite-denial recovery. The shared operator and untested paths remain in
the trust boundary.

A synthetic `iam:PassRole` fixture used an empty Lambda execution role. A
deployer with an identity allow for the exact role and function was explicitly
denied creating the function while its boundary denied passing the role.
After the trusted operator removed the boundary and IAM propagation, the
deployer created the function and its synthetic code reported the pinned
execution role identity. The boundary was restored and the function, roles
and boundary were removed and verified absent. An initial post-removal
creation was explicitly denied before propagation. No signing role, profile,
job or release credential was used; this tests one indirect service-role
path, not independent signer custody.

`experimental_signer_artifact_observation.py` is an unwired fixture-only
composition of the existing source and output readers. It rejects unequal
Signer pins before reads and compares two rounds of observations. Fake-client
tests cover mismatched pins and changed observations. This is not an atomic
snapshot or independent signature, freshness, custody or release verifier,
and does not prove that the Signer job wrote the selected output version.
The real signing fixture's submitting session also wrote directly to the
destination prefix during preflight, so that session identity alone cannot
distinguish the job output from a competing write.

A read-only CloudTrail lookup of the earlier synthetic signed deployment found
one matching Lambda `UpdateFunctionCode` management event in a bounded
window. Its request named the recorded S3 bucket, key and version, and its
service response reported the pinned function digest, signing job and profile.
The response status was `InProgress`; this event does not itself establish
completion or an attached `Enforce` configuration. A separate fixture reader
had observed completion and signing metadata. CloudTrail event and request
IDs, event time and revisions were first learned from the event, not
independently precommitted. Neither lookup completeness nor the event proves
who wrote the S3 version; audit history and administrators remain trusted.
`experimental_lambda_update_event_observation.py` is an unwired fixture-only
matcher for supplied events and pins; its fake tests include a forged event.
It does not authenticate event origin, freshness or history, verify a
signature, or authorize a release or recovery.

A synthetic queue-admin session fixture attached a role policy explicitly
denying sessions issued before a cutoff. A previously issued session could
update the queue before the policy and was explicitly denied on new requests
after propagation; a session issued after the cutoff was allowed. A single
long-poll process started before the deny was still pending when a separate
request from the old session was denied, and received a synthetic marker sent
after that denial. This observed overlap does not identify when SQS
authorized the long-poll, rule out stale policy replicas, cover in-flight
queue writes, or establish a general drain. Before teardown, a queue policy
explicitly denied the exact fixture role; a fresh role session was denied.
The role, policies and queue were removed and verified absent. The cutoff
does not invalidate credentials or block newer sessions, and the shared
fixture operator could change the relevant policies. Independently protected
assumption controls and an in-flight request drain remain required.

A synthetic queue-admin write fixture held delivery of a successful
`SetQueueAttributes` response in a local SDK hook while a later read from the
same older session was explicitly denied. The provider had returned success
before the deny; this is an unresolved client response, not evidence of a
server write completing afterward. The cooperating `WriterSequencer` remained
active and rejected a competing callback and reconciliation while the action
was held. It then remained blocked awaiting reconciliation until the fixture
operator asserted the known successful outcome. Its local storage and
caller-supplied reconciliation are trusted; it does not fence direct writers
or prove an independent request drain. Six concurrent same-value writes all
returned success before the observed deny.

A subsequent no-op write using that session also returned success after the
read denial. A second fixture using one SDK client and the same fixed session
did not observe a denial in 30 reads over about 34 seconds after policy
installation; that run is inconclusive for the deny/write sequence. A third
fixture pinned the same session identity and regional endpoint for the AWS
CLI and SDK: after one CLI read reported explicit denial, four SDK reads and
four no-op updates succeeded within about two seconds. The SDK recorded
one wire attempt and a provider request ID for each. A later bounded
CloudTrail management-event lookup matched all four write request IDs,
fixture session, queue and attributes with no recorded error; its null
response elements do not independently prove the HTTP responses. These
different clients and observations do not identify the cause, prove uniform
policy propagation or establish a drain. A queue-side deny for the exact
fixture role was installed before each teardown; the queues and roles were
removed and independently verified absent.

A fourth disposable queue fixture captured the normal CLI denial text and
repeated the paired-client check with the same fixed role-session credentials
and configured regional SQS endpoint. The CLI denial named the pinned role
session, queue and read action and reported an explicit identity-based policy
deny without naming a particular statement. Four subsequent SDK reads and
four same-value updates returned HTTP 200 with one observed SDK transmission
and a provider request ID each. A later CloudTrail management-event lookup
matched all four update request IDs, role session, queue and attributes with
no recorded error; null response elements do not independently prove the HTTP
responses. The queue role and queue were fenced, removed and independently
verified absent. This repeat does not identify the cause of the differing
decisions or establish SQS server authorization timing.

A scoped CloudTrail data-event trail is not assumed to be fixture-only in a
shared AWS account: AWS documents that delayed events delivered after
`StopLogging` are not evaluated against the trail selectors. A local plan
to join Signer output notifications to signed CloudTrail data logs was not
run in the shared account. Fixture-bucket S3 server access logs may offer
a narrower, best-effort observation, but have no equivalent signed-log
guarantee and do not provide a documented Signer job-to-write link. Neither
option establishes independent custody or Signer-to-version provenance by
matching time, key, principal or identical bytes alone.

A separate synthetic S3 server-access-log preflight used account-regional
source and log buckets and an S3-only notification queue. A synthetic
`PutObject` response and notification matched on request ID, exact version
and writer identity; the queue explicitly denied a direct IAM sender. No
matching access-log record appeared during a bounded observation window.
AWS describes those logs as best effort and potentially delayed for hours,
so this is inconclusive rather than proof of absence. Logging was disabled,
the delivery grant removed, and both account-regional buckets and the queue
were removed and independently verified absent. This does not prove delayed
deliveries drained or establish Signer-to-version provenance, custody or
independent administration; no Signer job or profile was created.

## Scoped qualification

Use only freshly created, synthetic resources and identities with exact pinned
identifiers. Before any live test, independently approve the test principal,
resource scope, expected non-destructive requests, rollback, cost and cleanup.
Observe the effective configuration from a separate read-only identity. Record
nonsecret evidence of both allowed and denied operations and the exact principal,
function qualifier, table identity and policy versions. A denial from one test
principal does not establish exclusion of all administrators or other request
paths; include effective organization controls and service-role delegation in
the independent review. A successful simulation is not a live enforcement test.

For enrollment, verify the exact fixed genesis and complete expected history,
then retry the same service-generated transaction and observe that the state
cannot change. A cached idempotent success is not itself a second write. Do not
claim that revocation or a later denial drains accepted in-flight requests. The
fixed transaction only addresses delayed duplicates while all other writers,
deletes, restores, and changes to code and configuration remain excluded.
Verify cleanup and retain only synthetic, nonsecret evidence. Any ambiguous
result, unreviewed principal, mutable control, unexpected response or change in
the pinned identity blocks activation.
