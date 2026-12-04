# Anti-rollback and recovery boundary

The queue, cooperating-writer sequencer, owner-attestation challenge ledger and
experimental durable preflight ledger are separate local SQLite databases. A
valid older copy can erase a callback tombstone, unresolved operation, consumed
challenge, job pin or expiry observation. SQLite transactions and schema
checks do not detect such a restore. Do not activate release access on the
strength of these databases alone.

The experimental checkpoint protocol, logical snapshot reader, local lock and
Blob conditional-store core are not connected to the host, sequencer, or
owner-attestation verifier. They do not provide a deployed authority or a
qualified fence. An independent authority and exhaustive integration remain
required before they could protect these components.

## Independent authority requirements

Use an independently administered authority outside the host and its backup,
restore, and credential domains. Its durable state must have linearizable reads
and conditional updates, a non-repeating revision, and a non-expiring exclusive
intent. A successful update must survive host loss and rollback. Pin the
authority, controller, repository and storage-incarnation identities in trusted
configuration that cannot be rolled back with the host. Protect authority
administration against deletion, replacement, unconditional writes, and restore
to an earlier state. Authenticate the authority and its clients. Merely keeping
a second local file, a hash chain, a signed old snapshot, or a database replica
in the same rollback domain does not meet these requirements.

The external intent must be recorded before any local mutation or GitHub side
effect. All cooperating entry points, including webhook ingress, callback
processing, authorization changes, challenge issuance and consumption, and
reconciliation, must participate. A consistent canonical logical snapshot
must cover all security-relevant state in all stores, including every permanent
run tombstone and unresolved operation, owner challenge and clock watermark,
review/key epochs, and relevant configuration. Hashing raw SQLite files is not
a substitute: journal and WAL bytes can change independently of logical state.
Take snapshots under a qualified exclusive boundary; prevent writers from
changing any included state between verification and reservation.

The current host uses process-local preflight evidence and loses its protected
job pins on restart. The experimental `durable_preflight.py` persists those
pins, expiry tombstones and clock watermark, but is not connected to the host
or to an independent authority. Its local failure latch cannot quarantine other
processes or survive restart. A valid older database can still erase a pin or
expiry observation. Anchor the evidence or independently prove a fresh-run-only
restart invariant before integrating a recovery controller.

The experimental intent records nonsecret target information for a callback,
repository-variable change or preflight observation before invoking the action.
Other authorization changes are unsupported. The generic checkpoint accepts an
arbitrary callable; `experimental_request_binding.py` only constructs inert
request descriptions and its dispatcher hard-denies all live effects. The
offline guarded model also hard-denies effects. GitHub does not accept an attempt
or deployment selector in that callback; a variable read followed by a write
is not an atomic compare-and-swap. A preflight intent is repository-wide and
does not identify the affected run, which must be investigated conservatively.

Settlement replaces the mutable current head and removes the target. The
experimental journal authority retains prior records in its assumed append-only
history and records a claimed applied/not-applied outcome and a digest of
nonsecret recovery evidence bound to the exact intent. Its verifier is an
external trust boundary: the commitment itself does not prove the outcome,
settlement or quiescence. An independently administered, authenticated journal
and independently verified evidence remain required for recovery after local
state loss. Preserve the nonsecret evidence independently: its digest cannot
reconstruct or authenticate it. Hash links alone cannot detect a restored or
replaced journal.

An unavailable authority, missing record, mismatched identity or state digest,
non-settled intent, uncertain conditional update, or incomplete local commit
must stop the affected controller. There is no automatic initialization, retry,
expiry, or selection of whichever copy appears newer. An anchor reservation
whose response is lost might or might not have taken effect; the client must
perform no action and consult the authority during offline investigation.
The prototype only accepts recovery of an existing intent. A mismatch against
a settled record has no built-in recovery path and stays blocked.

## Experimental components

`experimental_snapshots.py` reads and hashes logical queue, sequencer, owner
challenge and durable preflight state without returning payloads or signatures.
It requires an enrolled preflight ledger; its v2 digest is incompatible with
older three-store snapshots. It is not a complete controller snapshot and does
not itself lock out other writers.
`experimental_checkpoint_lock.py` holds one private host-local lock around an
experimental checkpoint action or recovery. Every local entry point would need
to use the same lock; it does not exclude GitHub writers or settle remote calls.
`experimental_preflight_quarantine.py` wraps preflight observations with the
same checkpoint used for modeled GitHub operations. Every result leaves an
intent requiring independent recovery, including successful observations;
this is a severe availability limitation. Direct use of the underlying evidence
or a separate authority bypasses the shared ordering. No host is wired to it.

`experimental_history_authority.py` models a journal as the sole checkpoint
authority, using conditional append and validating each history transition.
Its v2 recovery path requires a separately trusted verifier and rejects generic
intent settlement and older v1 entries; it does not migrate existing history.
The actual journal, authenticated current-head reads, immutable retention,
recovery evidence and protection from administrative rollback are all external
requirements. Local fake-journal tests do not establish those guarantees.

`experimental_dynamodb_journal.py` is a candidate single-region transport for
that journal. It reads a strongly consistent head and complete paginated
history, checks the head again, and conditionally appends the next entry and
advances the head in one transaction. It does not provision, enroll, or host
an authority service. Direct DynamoDB write credentials can bypass these
conditions, so a separately administered service must exclusively control
the table and validate every operation. Protect the table identity and its
administration from replacement and rollback; table identity checks alone do
not fence replacement between requests. Do not use asynchronous replicas,
backups or restored tables as an authoritative history without separately
establishing continuity. Every read scans the bounded history, which can be
expensive and eventually exhausts capacity. Only mock-client tests have run;
no AWS service, IAM configuration, durability or throughput is qualified.

`experimental_journal_service.py` is an unwired service core that reads the
current head or bounded validated history and constructs a new intent after
checking a trusted injected principal and resource allowlists. It rejects raw
appends and all recovery.
It does not authenticate IAM, serve HTTP, or authorize a GitHub effect. Its
server-generated intent ID also requires a client integration that consumes the
returned record; the existing checkpoint CAS interface is not that integration.
The supplied principal object is trustworthy only when a separately protected
ingress constructs it from authenticated server-side context.

The experimental API Gateway adapter checks pinned route and IAM identity
fields only after a trusted ingress has authenticated them. A direct Lambda
invoker can forge those fields; the default Lambda handler hard-denies until
direct invocation and event sources are independently excluded. The SigV4
client's API-ID-to-account binding also requires independent verification.
The guarded dispatcher remains hard-denied for real effects; its offline model
uses a four-store snapshot and an inert fixture transport. None of these
components implements the required GitHub fences.

`experimental_send_gate.py` models a race between a send-start claim and an
unsent-recovery claim. It is not integrated into the shared journal. A real
authority would need to enforce those one-way transitions in the same journal,
and every sender would need to use a one-shot, target-bound transport. It cannot
settle an already-started request or bind GitHub's callback to an attempt.

`experimental_unsent_journal.py` models those competing claims in one
conditional append stream. Its v3 format is incompatible with the existing v2
history, supports only one operation, and never sends or settles one. Under
independently protected journal and all-sender participation assumptions, an
unsent claim defeats a later compliant start; it still does not prove local
snapshot provenance or settlement of a previously started callback. Tests also
show that restoring or rewriting the authority defeats a hash chain. This
model is not integrated into the AWS service or a recovery verifier.

`recovery_attestation.py` verifies a signed recovery assertion tied to the
intent, repository, snapshot and outcome. It is a parser, not a recovery
verifier: it cannot establish the truth of the assertion, report contents,
quiescence, or remote settlement. It also needs a protected clock; a local
test demonstrates that rewinding time can revive an expired assertion.

`experimental_recovery_inspection.py` is an unwired fixture-only inspector.
It checks that separately supplied report bytes match the signed report digest
and bind the intent and snapshot to an independently supplied authority
incarnation, history revision and hash-chain head. It checks hash framing,
modeled transitions and structurally bound prior recovery commitments; it does
not fetch or verify the evidence for those historical commitments. It has no
recovery-verifier interface and cannot establish that the witness is current,
that the report is true, that an old request has settled, or that writers are
excluded. A copied or rolled-back witness can pass; no successful inspection
authorizes recovery. This format is for synthetic tests only.

In a disposable live fixture, a separate read-only AWS role read two synthetic
history entries atomically and scanned the pinned table after the fixture writer
inserted them. The inspector accepted a locally signed synthetic report and
rejected altered report, attempt, head and incarnation inputs. The reader's
write attempt was denied. The table was removed and no matching system backup
was found. The writer and witness pins were controlled by the same fixture
operator; this is neither an independently administered witness nor evidence
of freshness, writer exclusion, an actual remote outcome, or recovery.

`experimental_fixture_witness.py` only decodes a synthetic witness row against
supplied domain, incarnation and both tables' ARN and TableId pins. It does not
authenticate those pins or prove that the observed row is fresh. Offline tests
reject a journal-only rollback and equal-revision fork against a preserved
witness, and show that rolling back both the witness and journal can pass.

A separate live synthetic fixture used a journal table and a witness table
with different writer roles. The journal writer's direct witness write and the
witness role's direct journal write were explicitly denied. A third role read
both pinned table identities and the witness, which advanced from revision 2
to 4. After the operator intentionally rolled back only the fixture journal,
the newer witness rejected the older signed report; substituting the old
witness values in the local check accepted the same report. Both tables and
the witness role were removed, with no matching system backup. This shows the
effect of a preserved witness, not independent administration: the fixture
operator could assume the witness role and administer both tables. It does not
prove witness freshness, quiescence, remote settlement or recovery safety.

`experimental_fixture_witness_continuity.py` checks that a current synthetic
witness extends a separately supplied floor through the exact hash-linked
suffix, rejecting rollback and equal-revision forks against that floor. It
does not establish that the floor is independently protected or current, check
all transition semantics, or authorize recovery. Restoring both floor and
witness can still pass.

`experimental_fixture_witness_floor.py` models a serialized conditional floor
advance using the exact prior row and a hash-linked suffix. Offline tests cover
competing advances, stale readers, equal-revision forks, and mismatched suffixes.
The model does not authenticate the supplied history: a fabricated but linked
fork can pass, and replacing the floor with an older copy defeats freshness.

A separate synthetic fixture used an execution role whose identity policy
limited witness writes to transactions from a pinned Lambda function. The
table policy explicitly denied direct writes by the operator and reader, and
the operator could not directly assume the Lambda role. The fixture's fixed
genesis succeeded once; competing conditional advances yielded one commit
and one rejected condition, and stale or equal-revision fork requests were
rejected. A separate role read the pinned table identity and current row.
The operator could still invoke the function with chosen synthetic heads or
change code, roles and table policies, so these checks do not establish a
trusted history writer, independently administered freshness, or recovery.
The DynamoDB CreateTable API rejected `lambda:SourceFunctionArn` in the table
resource policy; the source-function condition was instead applied in the
fixture role's identity policy. The table, function, role and log group were
removed with no matching system backup. Neither placement is a production
qualification.

In another disposable fixture, direct operator and reader writes to the witness
table and direct operator assumption of the Lambda writer role were denied.
The authorized fixture administrator then updated the same Lambda function's
code and invoked it; a separate reader observed the synthetic witness move
from revision 2 back to revision 1. The function ARN, execution-role identity
and table policy stayed the same. The administrator was trusted in this test;
this demonstrates that raw-write denial and a source-function ARN do not
independently protect code or witness freshness. The fixture function, role,
table and log group were removed; no matching system backup was found.

`experimental_blob_authority.py` is a conditional-update core using an injected
transport; it has no live network adapter, service authentication, deployment,
or production configuration. Azure Blob's [conditional ETag updates](https://learn.microsoft.com/en-us/azure/storage/blobs/concurrency-manage)
are a candidate concurrency primitive. The Blob credential must remain inside
an independently administered service which validates transitions and excludes
unconditional writes. Storage account keys, management access, service identity,
resource replacement and privileged recovery are part of that trust boundary.
The core cannot enforce these requirements itself.
The target-bound Blob record format is v2; it rejects older records and does not
migrate them. Preserve and independently investigate any old authority state
before considering a separately reviewed replacement.

Version retention is not a monotonic head: Azure documents that uploaders can
[override default immutability policies](https://learn.microsoft.com/en-us/azure/storage/blobs/immutable-version-level-worm-policies),
and retention can expire. Confirm every version's protection and preserve
independent continuity evidence. [Asynchronous geo-replication can lose recent
writes on failover](https://learn.microsoft.com/en-us/azure/storage/common/storage-redundancy);
do not treat the normal endpoint after failover as proof of continuity. A
qualified design must detect such events and remain blocked until independent
recovery establishes the latest history. No real Blob authority has been
provisioned or validated for this prototype.

## Offline recovery requirements

Recovery is an explicitly trusted, independently reviewed operation, not an
automatic repair on process startup. Before changing either local or anchor
state:

1. Stop and isolate every controller, writer and request path; preserve the
   databases, journals, configuration and current authority record for review.
2. Establish that no prior actor or in-flight GitHub request can still apply.
   Process death, an unlocked file, or a lost HTTP response does not establish
   settlement. If delayed effects or the target attempt remain uncertain, keep
   release operations blocked.
3. Reconstruct and verify every affected run tombstone, operation and
   authorization decision using independent records. Recover all included
   stores together; an old backup is not evidence that later state never existed.
4. Bind the recovery decision to the exact current authority revision,
   operation, repository, controller, storage incarnation and reconstructed
   snapshot. Revalidate the GitHub writer inventory and authorization inputs;
   invalidate prior owner assertions and issue fresh challenges only after
   establishing a trustworthy clock and protected challenge state.
5. Conditionally record the reviewed recovery against the exact current
   authority revision. If that update is ambiguous or a concurrent change is
   observed, remain blocked and investigate rather than repeating an effect.

Authority loss, rollback, replacement, compromised credentials, or incomplete
history requires a separately reviewed re-establishment of trust; a restored
authority record cannot itself prove that no later operation occurred. Preserve
independent evidence and keep the release environment blocked while that is
unresolved.

The prototype delegates verification to an injected implementation. A no-op or
misconfigured verifier can clear an intent while the original action is still
running; a local counterexample test demonstrates this. An operator assertion
alone is not evidence of quiescence, settlement or snapshot provenance.

GitHub's protection callback does not accept the authority's revision as a
fencing token. Even a correctly integrated anti-rollback authority would not
prevent a direct GitHub writer or bind a callback to one attempt. Independent
admission and authorization-change controls, including their live
qualification, are still required. The release App key remains in the GitHub
environment secret.
