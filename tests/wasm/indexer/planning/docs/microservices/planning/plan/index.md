<a id="app-document-search"></a>
# Document Search refactor implementation plan

**Target environment** · Production, with compatibility and failure rehearsal in staging using separate resources and identities.

An authenticated v1 upload returns a receipt after Ingestion commits canonical bytes and the outbox entry together. The relay durably routes the accepted event. While Ready, Indexer reads the exact version, commits the guarded search projection and settles the delivery. Recoverable work retries and permanent failures go to tenant-scoped quarantine before settlement. Authorized replay uses the same write guard. The tenant can look up indexing progress while the original receipt remains valid. Ingestion and Indexer must each be releasable and reversible with accepted work pending. [Refactor baseline](../../../../../refactor/docs/microservices/architecture/refactor/index.md#app-document-search) · [Original seams and operating criteria](../../../../../v1/bundle/index.md#app-document-search) · [Application design](../../../../../v1/application.md#user-visible-workflow) · [Refactor constraints](../../../../../refactor/constraints.md)

The source establishes design intent. Deployed builds, state layouts, grants and operational limits still require evidence. All gates below are open. Parallel work starts with the evidence records. After their relevant decisions, the Ingestion changes, Indexer changes, runtime setup and status implementation can advance on their own dependencies. Staging must prove both compatibility release orders and both single-service rollbacks. In production, ship the compatible builds independently, verify exact-version support across eligible Ingestion and rollback images, canary guarded live indexing and quarantine, then enable replay and verify the tenant status path. [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases) · [Release sequence](#production-release)

## Discovery and design gates

<a id="task-audit-writers"></a>
### Verify persistence boundaries and enumerate writers

- **Sources** — [Service split](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-ingestion-indexing) · [Canonical state](../../../../../refactor/docs/microservices/architecture/refactor/index.md#data-canonical-documents) · [Outbox state](../../../../../refactor/docs/microservices/architecture/refactor/index.md#data-ingestion-outbox) · [Derived state](../../../../../refactor/docs/microservices/architecture/refactor/index.md#data-search-records)
- **Sequence** — Discovery, parallel.
- **Depends on** — None.
- **Owner** — Open.
- **Deliverable** — Review of schemas, grants, triggers, receipt and relay bookkeeping, administrative writers, migrations, repairs, backfills, rebuilds and deletes. Map each writer and transaction to an accountable service and review existing records for guard initialization.
- **Acceptance** — Trace a representative accepted upload to the same document/outbox commit. Identify every discovered way to change canonical state, the outbox, or derived records and versions. Cite the schema, grant or implementation evidence, including any shared writer or shared transaction that would invalidate the separation.

<a id="task-audit-upload-contract"></a>
### Capture deployed v1 receipt behavior

- **Sources** — [Durable receipt](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-durable-receipt) · [Upload operation and lost reply](../../../../../refactor/docs/microservices/architecture/refactor/index.md#op-upload-document) · [Upload contract](../../../../../refactor/docs/microservices/architecture/refactor/index.md#int-upload-v1)
- **Sequence** — Discovery, parallel.
- **Depends on** — None.
- **Owner** — Ingestion maintainers.
- **Deliverable** — Existing client/build fixtures for opt-in frame, authentication context, same-connection receipt and errors. Record behavior for commit failure, ambiguous commit, lost reply and client resubmission. Document supported behavior and any decision needed on retry or receipt recovery.
- **Acceptance** — Trace what a client can observe in each case. Record the supported receipt contract and any agreed change explicitly, with evidence from clients and stored receipts.

<a id="task-design-version-safety"></a>
### Prove exact reads, ordering and migration feasibility

- **Sources** — [Version safety](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-version-safe-indexing) · [Bytes contract](../../../../../refactor/docs/microservices/architecture/refactor/index.md#int-document-bytes) · [Index write contract](../../../../../refactor/docs/microservices/architecture/refactor/index.md#int-index-upsert) · [Independent scaling](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-scaling)
- **Sequence** — Discovery. Gather samples while the writer audit runs and use its findings to finish the proof.
- **Depends on** — [Writer audit](#task-audit-writers).
- **Owner** — Open.
- **Deliverable** — Request/response examples for tenant, document, version and correlation binding. Demonstrate ordered versions, a consistent served/current read, timeout and absence semantics, retention or authoritative supersession, and the atomic comparison-plus-mutation capability of the index store. Specify how to seed and preserve guards for existing records, including absent projections with previously applied versions. Measure representative bytes transfer for the indexing budget.
- **Acceptance** — Show that two versions of one document cannot be confused, that legacy records have an evidence-backed transition path, and that the highest applied version can survive rebuild and delete. Identify which old inputs remain readable and which can be proven superseded over the candidate queue and replay windows.

<a id="task-audit-delivery"></a>
### Verify broker settlement and legacy event attribution

- **Sources** — [Accepted-event contract](../../../../../refactor/docs/microservices/architecture/refactor/index.md#int-document-accepted) · [Broker delivery ownership](../../../../../refactor/docs/microservices/architecture/refactor/index.md#data-broker-delivery) · [Quarantine and replay requirement](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-indexing-recovery)
- **Sequence** — Discovery, parallel.
- **Depends on** — None.
- **Owner** — Open.
- **Deliverable** — Broker topology, routing confirmation and durability settings, ACK mode, retry and redelivery behavior, outbox and queue capacity and retention, and a sample of pending legacy outbox and broker work. Map trusted tenant binding, stable message identity and correlation from delivery metadata or original outbox records.
- **Acceptance** — Show what proves durable routing to the intended subscription, what preserves an unsettled or delayed retry, and whether legacy or malformed work can be attributed without trusting its payload. Demonstrate the retention and incident path for deliveries whose tenant cannot yet be established.

<a id="task-design-recovery"></a>
### Specify quarantine storage and the private replay contract

- **Sources** — [Recovery decision](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-indexing-recovery) · [Recovery contract](../../../../../refactor/docs/microservices/architecture/refactor/index.md#int-quarantine-replay) · [Tenant scope](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-tenant-scope)
- **Sequence** — Discovery. Draft in parallel and reconcile the final contract with delivery and version evidence.
- **Depends on** — [Version feasibility](#task-design-version-safety) · [Delivery audit](#task-audit-delivery).
- **Owner** — Indexer maintainers.
- **Deliverable** — Proposed physical placement and durability for Indexer-owned quarantine and replay state, immutable input/reference retention, operator transport and scoped grants, error and audit schema, request deduplication, leasing, outcome persistence and recovery. Define permanent-failure evidence and expected retry behavior.
- **Acceptance** — Demonstrate storage support for idempotent quarantine and atomic audit-plus-job creation. Show how original event data survives retry, supported rollback and the chosen replay window. Identify who may operate on each tenant and how cross-tenant access is denied.

<a id="task-discover-status"></a>
### Trace the tenant status lookup and compare owners

- **Sources** — [Status ownership decision](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-status-ownership) · [Status contract](../../../../../refactor/docs/microservices/architecture/refactor/index.md#int-index-status) · [Freshness requirement](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-asynchronous-freshness)
- **Sequence** — Discovery, parallel.
- **Depends on** — None.
- **Owner** — Open.
- **Deliverable** — Trace the current client lookup and any status writers to the key, receipt mapping and authoritative source. Compare Ingestion-facing composition and an Indexer-owned query against tenancy, data authority, freshness, and dependency-failure behavior.
- **Acceptance** — Provide client interaction examples and identify the writers and authority for each returned state. Propose endpoint, transport, authorization, response and error vocabulary for pending, indexed, quarantined and replaying work, and behavior for stale, missing and unavailable data. Surface the required freshness and availability decision.

<a id="task-audit-runtime"></a>
### Verify runtime placement, builds and rollback candidates

- **Sources** — [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases) · [Separate deployables](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-ingestion-indexing) · [Projected deployment](../../../../../v1/bundle/deployment.html#svc-ingestion)
- **Sequence** — Discovery, parallel.
- **Depends on** — None.
- **Owner** — Open.
- **Deliverable** — Inventory of production manifests, active and candidate artifact versions, routes and ports, TLS termination, regions/replicas, service identities, store grants, probes, staging resources and deployment control. Identify existing backlog formats, eligible instances, and where feature activation and rollback can be controlled per service.
- **Acceptance** — Trace upload, private bytes reads, broker, private storage and operator paths to their deployed or proposed routes and identities. Identify candidate bridge and rollback images with their known state/contract capabilities and record remaining gaps for the staging matrix.

<a id="gate-write-boundaries"></a>
### Confirm write authority and the local receipt transaction

- **Sources** — [Separate deployables](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-ingestion-indexing) · [Durable receipt](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-durable-receipt)
- **Depends on** — [Writer audit](#task-audit-writers).
- **Evidence to proceed** — Document/outbox writes are one local commit and writers are attributable to their service. Resolve secondary writer and grant gaps. Revisit the seam if a shared authoritative writer or joint cross-service transaction is required.
- **Blocks** — [Version safety decision](#gate-version-safety) · [Receipt path](#task-preserve-upload) · [Compatible state expansion](#task-expand-index-state).
- **Decision owner and status** — Open.

<a id="gate-upload-v1"></a>
### Confirm receipt compatibility and resolve the lost-reply decision

- **Sources** — [Durable receipt](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-durable-receipt) · [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases) · [Lost-reply case](../../../../../refactor/docs/microservices/architecture/refactor/index.md#op-upload-document)
- **Depends on** — [Client compatibility evidence](#task-audit-upload-contract).
- **Evidence to proceed** — Ingestion maintainers ratify v1 fixtures and document the supported result after a lost or ambiguous reply and resubmission. Preserving the existing behavior and explicitly deferring receipt recovery is an available decision if it preserves the receipt guarantee.
- **Blocks** — [Receipt path](#task-preserve-upload).
- **Decision owner and status** — Ingestion maintainers, open.

<a id="gate-version-safety"></a>
### Approve exact-version semantics and a guard migration

- **Sources** — [Version safety decision](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-version-safe-indexing) · [Idempotent indexing](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-idempotent-indexing)
- **Depends on** — [Version feasibility](#task-design-version-safety) · [Write boundaries](#gate-write-boundaries).
- **Evidence to proceed** — Agree on stable ordering, scoped served/current version semantics, temporary vs. permanent absence and supersession. Demonstrate exact-version retention or authoritative supersession for the proposed queue/replay windows and atomic guard support for existing and new records across every write, rebuild, backfill and delete path. Revisit the proposed API or storage approach if either proof fails.
- **Blocks** — [Exact-version API](#task-exact-bytes) · [Compatible state expansion](#task-expand-index-state) · [Recovery contract](#gate-recovery-design).
- **Decision owner and status** — Open.

<a id="gate-delivery-contract"></a>
### Prove durable routing, retry and legacy attribution

- **Sources** — [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases) · [Idempotent indexing](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-idempotent-indexing) · [Tenant scope](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-tenant-scope) · [Delivery contract](../../../../../refactor/docs/microservices/architecture/refactor/index.md#int-document-accepted)
- **Depends on** — [Delivery audit](#task-audit-delivery).
- **Evidence to proceed** — Verify durable routing to the intended subscription, ownership during retry and settlement, preservation of v1 identities and encoding, and trusted attribution for pending legacy deliveries. For any delivery with unresolved attribution, establish an integrity incident and retained-delivery procedure with Ingestion-assisted recovery before enabling terminal settlement of legacy work.
- **Blocks** — [Outbox relay](#task-outbox-relay) · [Guarded delivery handling](#task-live-indexing) · [Recovery contract](#gate-recovery-design).
- **Decision owner and status** — Open.

<a id="gate-recovery-design"></a>
### Approve durable, tenant-scoped quarantine and replay

- **Sources** — [Quarantine and replay](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-indexing-recovery) · [Tenant scope](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-tenant-scope) · [Recovery decision](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-indexing-recovery)
- **Depends on** — [Recovery design](#task-design-recovery) · [Delivery contract](#gate-delivery-contract) · [Version safety](#gate-version-safety).
- **Evidence to proceed** — Indexer maintainers approve placement, durability and transaction boundaries, original-input retention or references, replay transport and grants, lease and retry policy, audit/error semantics and caller idempotency. Show a persistent recovery path after lost ACK or a crashed replay. Reopen placement if it cannot preserve the scoped durability and settlement contract.
- **Blocks** — [Quarantine persistence and settlement](#task-quarantine) · [Operator replay](#task-replay).
- **Decision owner and status** — Indexer maintainers, open.

<a id="gate-status-contract"></a>
### Assign ownership and approve the tenant status contract

- **Sources** — [Status ownership](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-status-ownership) · [Asynchronous freshness](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-asynchronous-freshness)
- **Depends on** — [Status discovery](#task-discover-status).
- **Evidence to proceed** — Select the responder, lookup key and receipt correlation, authoritative state and writers, tenant access, interface and status vocabulary. Agree on freshness and availability expectations and stale, missing and unavailable behavior. Choose composition or a local query based on the evidenced source and preserve issued receipts.
- **Blocks** — [Status implementation](#task-status) · [Status release gate](#gate-status-release).
- **Decision owner and status** — Open.

<a id="gate-runtime-placement"></a>
### Verify network placement and deployment prerequisites

- **Sources** — [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases) · [Independent scaling](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-scaling) · [Tenant scope](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-tenant-scope)
- **Depends on** — [Runtime audit](#task-audit-runtime).
- **Evidence to proceed** — Confirm the independent deployment and scaling units, intended ingress/worker/data zones, private routes, TLS boundaries, identities, replicas and available staging equivalents. Identify actual artifact and store access for compatibility and recovery testing. Resolve gaps material to those paths.
- **Blocks** — [Staging runtime and grants](#task-stage-runtime).
- **Decision owner and status** — Open.

## Implementation tasks

<a id="task-stage-runtime"></a>
### Set up equivalent staging runtimes and scoped grants

- **Sources** — [Separate deployables](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-ingestion-indexing) · [Tenant scope](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-tenant-scope) · [Projected deployment](../../../../../v1/bundle/deployment.html#svc-ingestion)
- **Sequence** — Foundation; parallel with application work.
- **Depends on** — [Runtime placement](#gate-runtime-placement).
- **Owner** — Open.
- **Deliverable** — Independent deployment and scaling controls with public-edge v1 upload, private worker and data access, authenticated scoped bytes, and isolated staging resources. Grant `ingest-writer` publish access to the accepted channel, `indexer-reader` subscription and scoped bytes access, and `index-writer` derived-record upsert access through `SEARCH_INDEX_WRITE`. Restrict canonical/outbox writes to Ingestion authority. Provision final operator access with the [replay implementation](#task-replay).
- **Acceptance** — Demonstrate authorized access on each path and denial for unrelated resources, tenants or writes. Exercise deployment or scaling of either runtime without replacing the peer. Compare staging topology and grants with production intent and record any material differences before using the results to clear a release gate.

<a id="task-preserve-upload"></a>
### Preserve v1 upload and local receipt semantics

- **Sources** — [Durable receipt](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-durable-receipt) · [Upload](../../../../../refactor/docs/microservices/architecture/refactor/index.md#op-upload-document) · [Ingestion Ready](../../../../../refactor/docs/microservices/architecture/refactor/index.md#ingestion-ready) · [Baseline Healthy and Ready](../../../../../v1/bundle/index.md#svc-ingestion)
- **Sequence** — Ingestion implementation.
- **Depends on** — [Write boundaries](#gate-write-boundaries) · [v1 receipt compatibility](#gate-upload-v1).
- **Owner** — Ingestion maintainers.
- **Deliverable** — Authenticated v1 WebSocket upload, same-connection receipt after the joint commit, and upload admission based on the canonical and outbox commit path. Preserve tenant/request context and track relay failures and backlog separately from upload readiness.
- **Acceptance** — Check the wire fixtures against supported clients. Fail the joint commit and inject an ambiguous result. Neither permits a success receipt. A lost reply follows the agreed v1 behavior. Stop Indexer, then separately interrupt broker publication while the local commit path remains usable. A new valid upload commits both records and produces a valid receipt in each case. Pause uploads when local persistence becomes unusable and resume after restoration. Verify heartbeat progress separately and fail Healthy on event-loop stall.

<a id="task-outbox-relay"></a>
### Publish immutable v1 events from committed outbox rows

- **Sources** — [Outbox invariant](../../../../../refactor/docs/microservices/architecture/refactor/index.md#data-ingestion-outbox) · [Accepted-event contract](../../../../../refactor/docs/microservices/architecture/refactor/index.md#int-document-accepted) · [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases)
- **Sequence** — Ingestion implementation.
- **Depends on** — [Receipt path](#task-preserve-upload) · [Delivery contract](#gate-delivery-contract).
- **Owner** — Ingestion maintainers.
- **Deliverable** — Relay over AMQP/TLS that publishes committed `document.accepted.v1` work to `documents.accepted`. Preserve the v1 encoding and meanings of `event_id`, `tenant_id`, `document_id`, `document_version` and `correlation_id`. Add trusted tenant binding and stable message ID, using a compatible additive format. Finalize an outbox row only on confirmed durable routing to the intended subscription.
- **Acceptance** — Seed pre-existing and new rows. Broker loss and unconfirmed routing leave the row pending. Crash after durable publish but before recording confirmation, then retry and compare event IDs, payloads and binding across deliveries. Verify the same subscription sees the retry and a supported prior consumer can still parse it.

<a id="task-exact-bytes"></a>
### Add the tenant-scoped exact-version bytes read

- **Sources** — [Version safety decision](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-version-safe-indexing) · [Bytes contract](../../../../../refactor/docs/microservices/architecture/refactor/index.md#int-document-bytes) · [Tenant scope](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-tenant-scope)
- **Sequence** — Ingestion implementation; parallel with receipt and relay work after the applicable gate.
- **Depends on** — [Version safety](#gate-version-safety).
- **Owner** — Ingestion maintainers.
- **Deliverable** — Additive `version` selector for authenticated `GET /v1/documents/{document_id}` over HTTP/1.1/TLS. Return binary octets with served and current versions from one canonical read. Keep the unqualified request available. Implement the agreed retention, supersession and error behavior.
- **Acceptance** — Compare returned bytes and version metadata for old and current versions of pre-existing and new documents, including reads concurrent with a new version commit. Check unqualified client compatibility, wrong tenant/document denial and the agreed distinction between temporary absence, definitive absence and supersession.

<a id="task-expand-index-state"></a>
### Expand index storage and preserve guards through migration

- **Sources** — [Derived state invariant](../../../../../refactor/docs/microservices/architecture/refactor/index.md#data-search-records) · [Version safety decision](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-version-safe-indexing) · [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases)
- **Sequence** — Indexer foundation; before guarded writes are enabled.
- **Depends on** — [Write boundaries](#gate-write-boundaries) · [Version safety](#gate-version-safety).
- **Owner** — Indexer maintainers.
- **Deliverable** — Additive schema and restartable backfill that establish version guards and event identity using the agreed evidence. Migrate repair, rebuild, delete and other discovered derived writer paths so the highest applied version survives. Specify the order for running compatible writers, backfill and guard enforcement with concurrent traffic. Keep old reads and pending work compatible until the approved transition point.
- **Acceptance** — Rehearse with populated and deleted projections plus concurrent writes. Interruption and restart preserve progress and the highest known applied version. Rerunning the migration is safe and a supported rollback image can read and preserve expanded state. Any existing record whose safe guard cannot be established has an approved resolution before guarded processing is enabled for it.

<a id="task-atomic-projection"></a>
### Commit derived writes and version guards atomically

- **Sources** — [Idempotent indexing](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-idempotent-indexing) · [Index write contract](../../../../../refactor/docs/microservices/architecture/refactor/index.md#int-index-upsert) · [Tenant scope](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-tenant-scope)
- **Sequence** — Indexer implementation.
- **Depends on** — [Compatible state expansion](#task-expand-index-state).
- **Owner** — Indexer maintainers.
- **Deliverable** — One atomic compare-and-mutate operation per tenant/document as `index-writer`. Store the applied version and event identity with the derived effect and expose durable applied, duplicate or superseded outcomes. Route inconsistent event identity or version-to-content mappings for investigation. Treat uncertain outcomes as retryable.
- **Acceptance** — Run an exact repeat, distinct events with the same version, an older version after a newer write, a forced ambiguous commit and concurrent writes. Count durable effects and inspect the final guard. There is at most one effect per version and the projection cannot move backward. Verify another tenant's key cannot be affected.

<a id="task-indexer-admission"></a>
### Implement independent Indexer Healthy and Ready checks

- **Sources** — [Worker admission](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-worker-admission) · [Admission decision](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-worker-admission) · [Baseline Healthy and Ready](../../../../../v1/bundle/index.md#svc-indexer)
- **Sequence** — Indexer implementation; parallel with storage and Ingestion changes.
- **Depends on** — None.
- **Owner** — Indexer maintainers.
- **Deliverable** — Local loop heartbeat, deadline-bounded dependency checks and one admission control for polling, buffered deliveries and new replay leases. Ready requires usable write authorization from `SEARCH_INDEX_WRITE`, a reachable subscription and a reachable index store. In-flight delivery or replay settles only with a confirmed durable result. Otherwise allow redelivery or lease expiration. Keep the same shutdown behavior during a rollout.
- **Acceptance** — Report a distinct reason for each missing prerequisite and prove all three must be restored before admission resumes. Idle and dependency wait keep a progressing worker Healthy. A stalled loop fails Healthy and triggers runtime recovery. A canonical bytes outage remains a processing retry case.

<a id="task-live-indexing"></a>
### Process live deliveries with exact bytes and safe settlement

- **Sources** — [Index operation](../../../../../refactor/docs/microservices/architecture/refactor/index.md#op-index-document) · [Idempotent indexing](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-idempotent-indexing) · [Accepted-event contract](../../../../../refactor/docs/microservices/architecture/refactor/index.md#int-document-accepted)
- **Sequence** — Indexer integration.
- **Depends on** — [Delivery contract](#gate-delivery-contract) · [Exact-version bytes](#task-exact-bytes) · [Atomic projection](#task-atomic-projection) · [Worker admission](#task-indexer-admission).
- **Owner** — Indexer maintainers.
- **Deliverable** — Ready-gated consumer that validates schema, identity and trusted tenant binding, fetches and verifies the exact version as `indexer-reader`, derives the projection and conditionally commits it. ACK only after a confirmed durable write, verified prior commit or proven supersession. Retry temporary failures with bounded backoff and keep the original eligible for redelivery until any delayed retry handoff is durable. Route conclusive permanent failures to the quarantine path. Raise a retained-delivery incident on missing trusted attribution.
- **Acceptance** — Trace one v1 event through delivery, scoped read, durable projection and ACK in order. Inject a missing or mismatched served version, transient timeout, ambiguous write and failed retry handoff. The work stays retryable. Verify valid duplicates and superseded work settle safely and unresolved attribution cannot settle as a tenant case.

<a id="task-quarantine"></a>
### Persist permanent failures before settling broker deliveries

- **Sources** — [Quarantine and replay](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-indexing-recovery) · [Quarantine state](../../../../../refactor/docs/microservices/architecture/refactor/index.md#data-index-quarantine) · [Recovery operation](../../../../../refactor/docs/microservices/architecture/refactor/index.md#op-replay-indexing)
- **Sequence** — Indexer integration; storage can be built after the design gate and wired to live delivery handling once available.
- **Depends on** — [Recovery contract](#gate-recovery-design) · [Guarded delivery handling](#task-live-indexing).
- **Owner** — Indexer maintainers.
- **Deliverable** — Compatible quarantine storage and an idempotent upsert keyed by trusted tenant and stable message identity. Persist the original event or a durable immutable reference, correlation, failure reason and parseable document/version. Require definitive permanent-failure evidence, with dependency loss, credential failures and retry exhaustion remaining recoverable.
- **Acceptance** — Permanently unsupported input creates one tenant-visible case for authorized operators before ACK. Lost ACK and redelivery reuse the same case. Persistence failure leaves the delivery eligible for retry. A malformed but attributable event can be contained, while an unattributable one takes the retained incident path.

<a id="task-replay"></a>
### Implement authorized replay using the live write guard

- **Sources** — [Quarantine and replay](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-indexing-recovery) · [Tenant scope](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-tenant-scope) · [Recovery contract](../../../../../refactor/docs/microservices/architecture/refactor/index.md#int-quarantine-replay) · [Index write contract](../../../../../refactor/docs/microservices/architecture/refactor/index.md#int-index-upsert)
- **Sequence** — Indexer integration after quarantine state and the guarded path.
- **Depends on** — [Recovery contract](#gate-recovery-design) · [Quarantine](#task-quarantine) · [Staging runtime](#task-stage-runtime).
- **Owner** — Indexer maintainers.
- **Deliverable** — Private authenticated lookup and replay submission with approved operator transport and grants scoped to tenant and entry. Restrict quarantine and replay state writes to the Indexer worker. Commit requester, reason, request identity and job together before returning a reference. Deduplicate by request identity. Lease jobs while Ready and reuse the original tenant, event identity, version and correlation. Check canonical supersession before writing, then use the same exact-version and atomic guard path as live processing. Persist applied, duplicate, superseded or still quarantined outcome and retry recoverable failures.
- **Acceptance** — Same request identity returns the existing job, and a cross-tenant lookup or replay creates no job. Crash after index commit but before recording the job result and verify retry records the prior effect. Concurrent replay and live delivery of the same and older versions produce at most one effect per version. With an empty projection and a confirmed newer canonical version, replay of the old version records supersession without recreating it.

<a id="task-status"></a>
### Preserve the tenant-facing index-status lookup

- **Sources** — [Asynchronous freshness](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-asynchronous-freshness) · [Status decision](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-status-ownership) · [Lookup operation](../../../../../refactor/docs/microservices/architecture/refactor/index.md#op-lookup-index-status)
- **Sequence** — After ownership and contract approval, in parallel with indexing and recovery implementation.
- **Depends on** — [Status contract](#gate-status-contract).
- **Owner** — Open pending the status decision.
- **Deliverable** — Approved tenant-facing query, receipt correlation, response/error contract and backing reads or writes. Wire status changes through the agreed state owner and prove compatibility for pre-existing receipts and supported service builds.
- **Acceptance** — With representative receipt and state fixtures, verify the lookup response contract for known, missing, stale and unavailable state. A tenant can retrieve status only for its own receipts. Integrated evidence comes from the [staged status check](#task-verify-status).

## Staging evidence and release gates

<a id="task-verify-admission"></a>
### Rehearse each readiness loss and observe heartbeat independently

- **Sources** — [Worker admission](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-worker-admission) · [Worker Ready](../../../../../refactor/docs/microservices/architecture/refactor/index.md#indexer-ready) · [Worker Healthy](../../../../../refactor/docs/microservices/architecture/refactor/index.md#indexer-healthy)
- **Sequence** — Staging proof after the admission controls are available.
- **Depends on** — [Staging runtime](#task-stage-runtime) · [Indexer admission](#task-indexer-admission) · [Replay worker](#task-replay).
- **Owner** — Indexer maintainers.
- **Deliverable** — Fault-rehearsal traces for health, readiness, polling, buffered work, replay leases and in-flight settlement, plus measured detection and recovery timings.
- **Acceptance** — For each independent fault, start Healthy and Ready with polling and a progressing heartbeat. Separately invalidate write authorization, disconnect the subscription, and make the index store unreachable. For each loss, observe Ready close and no new polls, buffered admissions or replay leases while the heartbeat advances. Restore the failed prerequisite and verify all three pass and polling resumes, including credential restoration while idle. Separately stall the loop with its prerequisites available and observe Healthy fail. Exercise readiness loss during an ambiguous write and prove redelivery or lease expiry recovers the effect without double application. Verify a bytes-only outage retries through the processing path while the three readiness prerequisites remain usable.

<a id="task-verify-delivery-recovery"></a>
### Rehearse publication, settlement and replay with legacy work

- **Sources** — [Durable receipt](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-durable-receipt) · [Idempotent indexing](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-idempotent-indexing) · [Quarantine and replay](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-indexing-recovery) · [Tenant scope](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-tenant-scope)
- **Sequence** — Staging proof from client receipt to durable projection or recoverable state.
- **Depends on** — [Staging runtime](#task-stage-runtime) · [Outbox relay](#task-outbox-relay) · [Authorized replay](#task-replay).
- **Owner** — Open.
- **Deliverable** — End-to-end fault evidence on pre-existing and new data with correlated traces for joint commit, relay confirmation, delivery, bytes read, write/quarantine commit and settlement. Include recovery after broker loss, service restart and index outage.
- **Acceptance** — Trace an acknowledged upload while Indexer is stopped and observe indexing after restart. Force lost publish confirmation, lost consumer ACK, failed quarantine persistence and a replay crash after index commit. Reconcile receipts, outbox rows, broker deliveries, quarantine records, replay jobs and derived effects. Check legacy attribution or the retained incident procedure, cross-tenant rejection, and concurrent live and replay attempts for duplicate and stale versions. Every accepted item has a durable outcome or stays recoverable.

<a id="task-prove-operating-envelope"></a>
### Measure capacity, retention and operating limits

- **Sources** — [Independent scaling](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-scaling) · [Asynchronous freshness](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-asynchronous-freshness) · [Worker admission](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-worker-admission) · [Open operating evidence](../../../../../refactor/docs/microservices/architecture/refactor/index.md#open-questions)
- **Sequence** — Staging proof. Instrument during implementation and finish once the integrated paths are running.
- **Depends on** — [Staging runtime](#task-stage-runtime) · [Outbox relay](#task-outbox-relay) · [Authorized replay](#task-replay).
- **Owner** — Open.
- **Deliverable** — Dashboards and alert/runbook criteria for heartbeat age, readiness reasons, outbox age and growth, backlog and oldest delivery, retries, quarantine, replay and settlement errors. Measure connection load, indexing backlog/CPU, bytes transfer, dependency recovery, outbox and queue headroom and drain. Propose windows for queue, outbox and replay retention plus probe cadence, retry/backoff, lease and alert settings.
- **Acceptance** — Increase connected clients while holding index load steady, then increase backlog and Indexer CPU demand separately. Demonstrate scaling one service independently of the other. Exercise a backlog and drain within the proposed envelope. Verify that canonical version availability or authoritative supersession, retained original input, broker/outbox durability and supported rollback windows cover the same scenarios. Record all unagreed thresholds.

<a id="task-verify-status"></a>
### Verify tenant lookup against real indexing and recovery outcomes

- **Sources** — [Asynchronous freshness](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-asynchronous-freshness) · [Status ownership](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-status-ownership) · [Status operation](../../../../../refactor/docs/microservices/architecture/refactor/index.md#op-lookup-index-status)
- **Sequence** — Staging proof after the status implementation and live/replay paths are available.
- **Depends on** — [Status implementation](#task-status) · [Staging runtime](#task-stage-runtime) · [Authorized replay](#task-replay).
- **Owner** — Open pending the status decision.
- **Deliverable** — Tenant-level status and receipt compatibility evidence across supported builds.
- **Acceptance** — Query both pre-existing and new receipts during an Indexer outage, after indexing, during quarantine and through authorized replay. Check status, freshness and stale/unavailable responses against the approved contract. Other tenants cannot use the receipt or lookup key to retrieve this status. Exercise mixed responder and peer builds and rollback of any changed responder with receipts and work pending. If status adds persisted state, show that its migration and rollback preserve receipt correlation and authoritative state.

<a id="task-rehearse-release-matrix"></a>
### Exercise both release orders and both single-service rollbacks

- **Sources** — [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases) · [Separate deployables](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-ingestion-indexing) · [Version safety](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-version-safe-indexing) · [Recovery decision](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-indexing-recovery)
- **Sequence** — Staging proof after core delivery and recovery integration. Can run alongside operating measurements and status verification.
- **Depends on** — [Delivery and recovery rehearsal](#task-verify-delivery-recovery) · [Admission rehearsal](#task-verify-admission).
- **Owner** — Open.
- **Deliverable** — Artifact/version and schema matrix for both compatibility release orders, old/new instances coexisting, and Ingestion-only and Indexer-only rollback with the peer fixed. Define eligible rollback targets, deployment and activation controls, supported mixed combinations, and restart or recovery steps. Include evidence for interrupted additive migration/backfill.
- **Acceptance** — Seed old outbox rows, queued v1 deliveries, existing projections and receipts, quarantine entries and leased or pending replay jobs as applicable. Exercise Ingestion-first and Indexer-first compatibility rollout with baseline behavior preserved until prerequisites for activation hold. After activation, test each single-service rollback using proposed approved targets with backlog and mixed instances. Verify v1 frame and wire encoding, unqualified bytes, and current status behavior during compatibility deployment. All eligible Ingestion instances and rollback images honor exact-version reads before any relying Indexer is activated. Indexer targets honor the active guard and live settlement rules and preserve expanded state. If a target cannot lease replay work, show that jobs remain durable and resume after upgrade. During shutdown, confirm durable in-flight work or release the rest for redelivery or lease expiry. Reconcile receipts, pending work and state before and after each case, including resumption without loss, wrong bytes or duplicate/stale effects.

<a id="gate-safe-rollback"></a>
### Clear independent compatibility deployment and rollback

- **Sources** — [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases) · [Separate deployables](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-ingestion-indexing) · [Version safety](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-version-safe-indexing)
- **Depends on** — [Release matrix](#task-rehearse-release-matrix).
- **Evidence to proceed** — Approve build IDs and supported mixed combinations for both release orders and both rollback directions, a compatibility window, and a tested recovery procedure. Confirm pre-existing receipts and backlog survive all scenarios. Show additive migrations and guards preserve newer state and verify the exact bytes capability on every eligible Ingestion and rollback image. A rollback target that cannot preserve the active v1, guard, or recovery invariants is ineligible. If either service lacks a viable target, keep the dependent behavior off and produce a compatible target.
- **Blocks** — [Ingestion compatibility release](#task-ship-ingestion) · [Indexer compatibility release](#task-ship-indexer) · [Production operating envelope](#gate-operating-envelope) · [Status release gate](#gate-status-release) · [Compatibility retirement](#gate-retire-compatibility).
- **Decision owner and status** — Open.

<a id="gate-operating-envelope"></a>
### Accept the capacity, recovery and readiness limits for production

- **Sources** — [Worker admission](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-worker-admission) · [Independent scaling](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-scaling) · [Asynchronous freshness](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-asynchronous-freshness) · [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases)
- **Depends on** — [Readiness evidence](#task-verify-admission) · [Capacity and limits evidence](#task-prove-operating-envelope) · [Approved compatibility window](#gate-safe-rollback).
- **Evidence to proceed** — Agree on readiness probe cadence and deadlines, heartbeat and recovery thresholds, retry/backoff and lease policy, backlog/capacity limits, freshness-related limits and alert/stop thresholds. Approve queue, outbox, canonical and recovery retention or supersession together with the rollback window. Validate each independent readiness recovery against the agreed bounds. Record numeric targets or an explicit approved operating criterion where the design leaves the target open.
- **Blocks** — [Guarded indexing and quarantine canary](#task-activate-indexing).
- **Decision owner and status** — Open.

<a id="gate-replay-enablement"></a>
### Clear operator replay after production quarantine is verified

- **Sources** — [Quarantine and replay](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-indexing-recovery) · [Tenant scope](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-tenant-scope) · [Idempotent indexing](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-idempotent-indexing)
- **Depends on** — [Delivery and recovery rehearsal](#task-verify-delivery-recovery) · [Guarded indexing and quarantine canary](#task-activate-indexing).
- **Evidence to proceed** — Confirm trusted attribution, durable quarantine before settlement, tenant-scoped grants, recoverable original inputs and jobs, and a shared guard across live and replay paths in all supported builds. Verify recorded staging evidence for cross-tenant denial, duplicate, stale and empty-projection cases, plus resumption of leased jobs after rollback. The production guarded live and quarantine canary meets its acceptance checks.
- **Blocks** — [Production replay enablement](#task-enable-replay).
- **Decision owner and status** — Indexer maintainers, open.

<a id="gate-status-release"></a>
### Clear tenant status for production

- **Sources** — [Asynchronous freshness](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-asynchronous-freshness) · [Status ownership](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-status-ownership) · [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases)
- **Depends on** — [Approved status contract](#gate-status-contract) · [Staged status evidence](#task-verify-status) · [Rollback targets and supported combinations](#gate-safe-rollback).
- **Evidence to proceed** — Show tenant-scoped lookup of existing and new receipts through lag, success, quarantine and replay within the agreed freshness and unavailable behavior. If the implementation changes either service's build or persisted state, qualify the changed build and its rollback candidate with the peer fixed and pending work preserved. Keep the status part of the refactor open until the contract and proof are complete.
- **Blocks** — [Production status rollout and verification](#task-release-status).
- **Decision owner and status** — Open pending the status decision.

<a id="production-release"></a>
## Production release steps

<a id="task-ship-ingestion"></a>
### Release Ingestion compatibility independently

- **Sources** — [Separate deployables](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-ingestion-indexing) · [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases) · [Bytes contract](../../../../../refactor/docs/microservices/architecture/refactor/index.md#int-document-bytes)
- **Sequence** — Compatibility deployment. Can ship before or after Indexer compatibility in a proven combination.
- **Depends on** — [Rollback and mixed-build gate](#gate-safe-rollback).
- **Owner** — Ingestion maintainers.
- **Deliverable** — Compatible Ingestion build with applicable additive state changes and both bytes request forms. Deploy gradually with accepted work pending. Retain an approved rollback build.
- **Acceptance** — Verify each eligible Ingestion instance and rollback image against the exact-version API, unqualified reads and v1 upload and receipt fixtures. Monitor local commit/receipt correlation, outbox age and routing. Halt on receipt or contract regressions, retain committed rows and queued work, then return only Ingestion to the proven compatible target and verify receipt and relay recovery.

<a id="task-ship-indexer"></a>
### Release Indexer compatibility independently

- **Sources** — [Separate deployables](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-ingestion-indexing) · [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases) · [Derived state and version guard](../../../../../refactor/docs/microservices/architecture/refactor/index.md#data-search-records)
- **Sequence** — Compatibility deployment. Can ship before or after Ingestion compatibility in a proven combination.
- **Depends on** — [Rollback and mixed-build gate](#gate-safe-rollback).
- **Owner** — Indexer maintainers.
- **Deliverable** — Apply backward-compatible expansions before any binary depends on them. Roll out the compatibility build and preserve supported baseline behavior while exact-version-dependent indexing and quarantine activation are pending. Keep replay admission disabled until its gate clears.
- **Acceptance** — Mixed instances process supported backlog shapes and preserve existing and expanded state, receipt validity and settlement guarantees. Verify heartbeat, Ready, backlog age, retry and settlement signals. Halt on regressions and revert only Indexer to its proven target. Complete in-flight work only with a confirmed durable result and release the rest for redelivery or lease expiry. Verify the resumed worker drains pending work.

<a id="task-activate-indexing"></a>
### Canary guarded indexing and quarantine on compatible builds

- **Sources** — [Version safety](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-version-safe-indexing) · [Recovery decision](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-indexing-recovery) · [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases)
- **Sequence** — After both production compatibility releases and before replay admission.
- **Depends on** — [Ingestion compatibility release](#task-ship-ingestion) · [Indexer compatibility release](#task-ship-indexer) · [Operating envelope](#gate-operating-envelope).
- **Owner** — Open.
- **Deliverable** — Verify exact reads on all eligible Ingestion images, finish or verify guard initialization and writer migration, and confirm that only compatible writers can touch the activation scope. Enable guarded exact-version indexing and durable quarantine in a controlled scope, then expand with reviewed evidence.
- **Acceptance** — With accepted v1 work pending, observe receipt-after-commit, outbox and queue drain, verified exact bytes, write-before-ACK and quarantine-before-ACK. Check Healthy and Ready separately and monitor retries, settlement errors, oldest work, quarantine and integrity incidents against approved limits. Stop expansion on invalid receipts, missing durable work, unexpected tenant/version/settlement behavior, or approved threshold breaches. Pause affected admission, preserve documents, outbox and queue state, guards and quarantine, and use the proven single-service recovery path for the affected component. Reconcile work and restore readiness before resuming.

<a id="task-enable-replay"></a>
### Enable tenant-scoped operator replay

- **Sources** — [Quarantine and replay](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-indexing-recovery) · [Tenant scope](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-tenant-scope) · [Recovery contract](../../../../../refactor/docs/microservices/architecture/refactor/index.md#int-quarantine-replay)
- **Sequence** — After guarded indexing and quarantine are stable.
- **Depends on** — [Replay go/no-go](#gate-replay-enablement).
- **Owner** — Indexer maintainers.
- **Deliverable** — Enable the approved private operator path and replay leases in the verified scope. Observe job, audit and guard outcomes before expansion.
- **Acceptance** — A controlled authorized replay produces the agreed durable outcome while preserving at-most-one effect per version. Verify scoped access, audit, retry and lease recovery signals. On scope, version, lease or durability failure, suspend replay admission, preserve entries, guards and jobs, and recover with the tested compatible Indexer target. Resume eligible jobs only after reconciliation and Ready recovery.

<a id="task-release-status"></a>
### Release and verify the tenant status path

- **Sources** — [Asynchronous freshness](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-asynchronous-freshness) · [Status ownership](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-status-ownership) · [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases)
- **Sequence** — Preserve supported lookup behavior through compatibility deploys. Complete the production verification after live indexing and replay activation.
- **Depends on** — [Status release gate](#gate-status-release) · [Production replay enablement](#task-enable-replay).
- **Owner** — Open pending the status decision.
- **Deliverable** — Roll out any status change through its assigned service and compatible contract. Record production lookup evidence and the service-specific rollback path for status changes.
- **Acceptance** — In the approved production verification scope, compare tenant lookup of existing and new receipts with indexed, delayed, terminal and replay outcomes. Verify the agreed freshness and unavailable behavior. Stop expansion on incorrect status, cross-tenant disclosure, receipt regression or agreed threshold breach. Return the affected responder to its compatible path and preserve receipts and authoritative state.

<a id="gate-retire-compatibility"></a>
### Clear retirement of transitional compatibility support

- **Sources** — [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases) · [Separate deployables](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-ingestion-indexing) · [Version safety](../../../../../refactor/docs/microservices/architecture/refactor/index.md#dec-version-safe-indexing)
- **Depends on** — [Production status verification](#task-release-status) · [Compatible production activation](#task-activate-indexing) · [Approved rollback window](#gate-safe-rollback).
- **Evidence to proceed** — Confirm old queued work covered by the compatibility window has drained, the approved rollback window is closed, and remaining supported builds and clients can read the retained formats. Confirm guards and any still-recoverable quarantine and replay state survive cleanup. A change requiring a new wire version needs a separate compatibility design.
- **Blocks** — [Retirement of obsolete transition support](#task-retire-compatibility).
- **Decision owner and status** — Open.

<a id="task-retire-compatibility"></a>
### Retire obsolete transition support if required

- **Sources** — [Independent releases](../../../../../refactor/docs/microservices/architecture/refactor/index.md#req-independent-releases) · [Derived state invariant](../../../../../refactor/docs/microservices/architecture/refactor/index.md#data-search-records)
- **Sequence** — Post-release, conditional on the retirement decision.
- **Depends on** — [Compatibility retirement gate](#gate-retire-compatibility).
- **Owner** — Open.
- **Deliverable** — A scoped cleanup of approved transitional artifacts or fields, following the verified migration and recovery procedure.
- **Acceptance** — Repeat supported v1 receipt, accepted-event, bytes and status checks after cleanup. Verify version guards, unresolved work and retained replay input/jobs are still recoverable. Check that approved rollback builds and retained backlog can read all remaining state.
