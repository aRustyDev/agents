<a id="app-document-search"></a>
# Document Search architecture refactor

**Proposed for production.** Ingestion API and Indexer can release and roll back independently while accepted work remains in the outbox or broker. Ingestion issues a receipt after its local commit and keeps accepting uploads during an Indexer outage. Indexer retries recoverable failures, durably quarantines permanent failures by tenant, and replays under the same index version guard used for live delivery.

The scope covers upload, publication, indexing, quarantine and replay, and the existing index-status lookup. The seam bundle and its application source document design intent. Running placement, deployed versions, storage guarantees, and writer paths remain unverified. The versioned bytes contract, quarantine and replay path, and rollback rules below are proposed. [Baseline seam bundle](../../../../../v1/bundle/index.md) · [Application design](../../../../../v1/application.md) · [Refactor constraints](../../../../constraints.md)

## Requirements

| Requirement | Observable acceptance | Source |
| --- | --- | --- |
| <a id="req-independent-releases"></a>Independent releases | Upgrade and roll back either service with old and new instances coexisting and accepted v1 work pending. Receipts stay valid, queued work survives, and processing resumes with a compatible peer. | [Independent releases section](../../../../constraints.md), lines 3–5 · [Baseline split](../../../../../v1/bundle/index.md#dec-ingestion-indexing) |
| <a id="req-durable-receipt"></a>Durable receipt | A successful authenticated v1 upload returns `receipt_id` only after canonical bytes and the outbox entry commit together. With Indexer stopped and the local commit path available, the next valid upload still receives a receipt. | [Independent releases section](../../../../constraints.md), lines 3–5 · [Baseline receipt requirement](../../../../../v1/bundle/index.md#req-durable-receipt) |
| <a id="req-asynchronous-freshness"></a>Asynchronous freshness | An accepted document may become searchable later. The issued receipt stays valid during delay, and the tenant can ask for index status. The design supplies no numeric freshness or status availability target. | [Baseline freshness requirement](../../../../../v1/bundle/index.md#req-asynchronous-freshness) |
| <a id="req-idempotent-indexing"></a>Idempotent indexing | A normal delivery is acknowledged after a durable index write. Redelivery after an ambiguous write or lost ACK produces no second effect, and a lower version cannot replace a newer projection. | [Indexing recovery section](../../../../constraints.md), lines 7–9 · [Baseline indexing requirement](../../../../../v1/bundle/index.md#req-idempotent-indexing) |
| <a id="req-indexing-recovery"></a>Quarantine and replay | A recoverable failure retries. A permanent failure is recorded durably under the authenticated tenant before the source delivery is settled. An authorized replay produces at most one effect for the version and cannot apply a stale version. | [Indexing recovery section](../../../../constraints.md), lines 7–9 |
| <a id="req-tenant-scope"></a>Tenant scope | Tenant-scoped bytes reads, quarantine lookups, and replay enforce the tenant and document or entry boundary. A cross-tenant replay is rejected and creates no job. The index write identity can upsert only derived records. | [Baseline tenant-scope requirement](../../../../../v1/bundle/index.md#req-tenant-scope) · [Indexing recovery section](../../../../constraints.md), lines 7–9 |
| <a id="req-worker-admission"></a>Worker admission | Independently fail the write credential, subscription, and index store. Each loss closes polling while the local heartbeat continues. Polling resumes after all three recover. A stalled loop fails Healthy. | [Lost prerequisites section](../../../../constraints.md), lines 11–13 · [Baseline worker admission](../../../../../v1/bundle/index.md#req-worker-admission) |
| <a id="req-independent-scaling"></a>Independent scaling | Ingestion can scale for connected clients and Indexer for backlog and CPU through their own runtime units. Capacity and scaling thresholds remain open. | [Baseline scaling requirement](../../../../../v1/bundle/index.md#req-independent-scaling) |

## Services and state ownership

<a id="dom-ingestion"></a>
<a id="svc-ingestion"></a>
### Ingestion API

The Ingestion maintainers own the edge API, outbox relay and canonical bytes handler as one release unit. Ingestion owns the upload and bytes contracts and the accepted-event schema. Its durable commit path serves upload admission. Its relay requires broker access for eventual publication. [Baseline service](../../../../../v1/bundle/index.md#svc-ingestion) · [Baseline ingestion domain](../../../../../v1/bundle/index.md#dom-ingestion)

<a id="dom-search-indexing"></a>
<a id="svc-indexer"></a>
### Indexer

The Indexer maintainers own the private worker as a separate release unit, including projection, delivery handling, quarantine, and replay execution. It uses the subscription and scoped bytes API as `indexer-reader` and the index store as `index-writer`. Indexer owns a separate logical quarantine store and the private replay interface. The store's physical placement and replay transport are open. [Baseline service](../../../../../v1/bundle/index.md#svc-indexer) · [Baseline indexing domain](../../../../../v1/bundle/index.md#dom-search-indexing)

| State | Accountable owner, write path, and invariant |
| --- | --- |
| <a id="data-canonical-documents"></a>Canonical documents | Ingestion writes tenant-scoped documents and bytes on upload with the outbox insert. It serves exact versions through the bytes contract. [Baseline canonical state](../../../../../v1/bundle/index.md#data-canonical-documents) |
| <a id="data-ingestion-outbox"></a>Outbox | Ingestion inserts on upload. Its relay marks or clears a row only after confirmed durable routing to the intended subscription. Publish retries reuse the immutable event identity and payload. [Baseline outbox](../../../../../v1/bundle/index.md#data-ingestion-outbox) |
| <a id="data-accepted-channel"></a>Accepted event channel | Ingestion publishes as `ingest-writer`. The managed broker owns the runtime queue on `documents.accepted`. [Baseline channel](../../../../../v1/bundle/index.md#data-accepted-channel) |
| <a id="data-broker-delivery"></a>Broker delivery state | The broker owns delivery and settlement. Indexer initiates settlements on its subscription after it has durable evidence of the outcome. [Baseline delivery state](../../../../../v1/bundle/index.md#data-broker-delivery) |
| <a id="data-search-records"></a>Derived records and version guard | Indexer writes the search projection. The index store atomically commits the derived effect and its version guard for each tenant and document. The highest applied version remains available through rollback and any rebuild or delete path. [Baseline derived records](../../../../../v1/bundle/index.md#data-search-records) |
| <a id="data-index-quarantine"></a>Quarantine and replay records | Indexer records the original event or a durable reference, trusted tenant, stable message identity, document/version when parseable, correlation, and failure reason. It updates replay jobs and audit history through the tenant-scoped recovery interface. |

The baseline blocks stay in their current domains. The polling gate controls new work, and quarantine and replay extend delivery handling inside Indexer.

| Parent | Carried-forward blocks |
| --- | --- |
| Ingestion API | <a id="blk-document-acceptance"></a>[Document acceptance](../../../../../v1/bundle/index.md#blk-document-acceptance), <a id="blk-event-publication"></a>[event publication](../../../../../v1/bundle/index.md#blk-event-publication), <a id="blk-canonical-access"></a>[canonical document access](../../../../../v1/bundle/index.md#blk-canonical-access) |
| Document acceptance | <a id="blk-upload-ingress"></a>[Upload ingress](../../../../../v1/bundle/index.md#blk-upload-ingress), <a id="blk-document-outbox-commit"></a>[document and outbox commit](../../../../../v1/bundle/index.md#blk-document-outbox-commit) |
| Event publication and canonical document access, respectively | <a id="blk-outbox-relay"></a>[Outbox relay](../../../../../v1/bundle/index.md#blk-outbox-relay), <a id="blk-bytes-api"></a>[canonical bytes handler](../../../../../v1/bundle/index.md#blk-bytes-api) |
| Indexer | <a id="blk-worker-admission"></a>[Worker admission](../../../../../v1/bundle/index.md#blk-worker-admission), <a id="blk-search-projection"></a>[search projection](../../../../../v1/bundle/index.md#blk-search-projection) |
| Worker admission | <a id="blk-polling-gate"></a>[Polling gate and heartbeat](../../../../../v1/bundle/index.md#blk-polling-gate) |
| Search projection | <a id="blk-event-consumer"></a>[Accepted-event consumer](../../../../../v1/bundle/index.md#blk-event-consumer), <a id="blk-canonical-fetcher"></a>[canonical bytes client](../../../../../v1/bundle/index.md#blk-canonical-fetcher), <a id="blk-index-writer"></a>[derived index writer](../../../../../v1/bundle/index.md#blk-index-writer) |

## Operations and contracts

<a id="op-upload-document"></a>
### Upload document

The <a id="actor-tenant-client"></a>authenticated tenant sends filename and bytes on the opt-in v1 WebSocket connection. Ingestion establishes `tenant_id` and `request_id`, commits the canonical document and outbox entry together, then returns `receipt_id`. If the commit fails or cannot be confirmed, Ingestion cannot report success. A lost reply can leave the client uncertain even after a successful commit. Client retry and receipt recovery semantics are open. [Baseline upload operation](../../../../../v1/bundle/index.md#op-upload-document) · [Upload blueprint](../../../../../v1/bundle/blueprint-upload-document.html#op-upload-document)

- <a id="int-upload-v1"></a>**Upload v1.** Ingestion owns the authenticated WebSocket/TLS/TCP request and same-connection receipt. Preserve the frame and receipt across the rollout. [Baseline upload contract](../../../../../v1/bundle/index.md#int-upload-v1)
- <a id="int-ingestion-store"></a>**Ingestion persistence.** Ingestion owns the local transaction and reads committed state for publication and canonical access. Upload admission depends on the durable document/outbox commit path. If the broker is unavailable, committed outbox work waits for the relay to resume. [Baseline store contract](../../../../../v1/bundle/index.md#int-ingestion-store)

<a id="op-index-document"></a>
### Index an accepted document

1. The relay reads committed outbox work and publishes to the <a id="sys-managed-broker"></a>managed broker. Until durable routing is confirmed, the relay keeps the outbox entry pending. A crash after publish and before recording confirmation can publish the same event again. [Accepted-event contract](#int-document-accepted) · [Baseline broker](../../../../../v1/bundle/index.md#sys-managed-broker)
2. While [Ready](#indexer-ready), Indexer receives at-least-once deliveries and validates schema, identity and tenant binding. It fetches the exact canonical version as `indexer-reader` and derives the search record. [Canonical bytes contract](#int-document-bytes)
3. Indexer conditionally commits the projection as `index-writer` and sends the normal ACK only after the store confirms the durable write. A redelivery may ACK after verifying a prior commit. A provably superseded delivery can be settled as a no-op. [Index write contract](#int-index-upsert)
4. Transient failures such as network errors, timeouts, or dependency outages retry with bounded backoff. An ambiguous write result is retried through the same guard. When responsibility moves to a delayed retry, require durable handoff or leave the original delivery eligible for redelivery. Definitive permanent failures follow the quarantine path. [Quarantine and replay](#op-replay-indexing) · [Baseline indexing operation](../../../../../v1/bundle/index.md#op-index-document) · [Indexing blueprint](../../../../../v1/bundle/blueprint-index-document.html#op-index-document)

<a id="int-document-accepted"></a>
**Accepted-event contract.** Ingestion owns `document.accepted.v1` on `documents.accepted` over AMQP/TLS/TCP. The v1 payload carries `event_id`, `tenant_id`, `document_id`, `document_version`, and `correlation_id`. The relay preserves those meanings and sends a trusted tenant binding and stable message ID in delivery context so even a malformed body stays attributable. Verify that queued legacy deliveries have equivalent trusted metadata or that the original outbox can establish attribution. If attribution fails, raise a delivery integrity incident and retain the delivery for recovery until Ingestion can establish its tenant. Broker ordering is unnecessary for version safety. [Baseline publish, delivery and ACK contract](../../../../../v1/bundle/index.md#int-document-accepted)

<a id="int-document-bytes"></a>
**Canonical bytes contract.** Ingestion adds an explicit `version` selector to the tenant- and document-scoped `GET /v1/documents/{document_id}` over HTTP/1.1/TLS/TCP. The proposed version-qualified request returns binary octets bound to the requested version and identifies the served and current versions from the same canonical read. Indexer verifies the served version before writing. Ingestion keeps serving existing unqualified v1 clients during rollout. Missing version semantics, temporary absence, or an unreachable API prompt retry. A definitive permanent absence can enter quarantine, and confirmed supersession can end a replay as a no-op. Canonical versions must remain readable for the agreed maximum queue and replay windows, or Ingestion must be able to confirm supersession. [Baseline bytes contract](../../../../../v1/bundle/index.md#int-document-bytes)

<a id="int-index-upsert"></a>
**Index write contract.** Ingestion supplies a stable ordered version per tenant/document or equivalent authoritative ordering. Indexer applies the write with a single atomic comparison and mutation on that key, recording the applied version and event identity alongside the derived effect. An exact repeat verifies the prior commit, an older version is superseded, and a distinct event for the same version cannot create another effect. Inconsistent event identity or version-to-content mappings are contract violations for investigation. An uncertain result returns to retry. Before replay writes, Indexer also checks canonical supersession so an older event cannot recreate a version already superseded in Ingestion when the projection is empty. The index guard serializes concurrent live and replay writes and prevents the projection from moving backward. A newer canonical commit can still lead the asynchronous projection. [Baseline index write contract](../../../../../v1/bundle/index.md#int-index-upsert)

<a id="op-replay-indexing"></a>
### Quarantine and replay a permanently failed delivery

1. Indexer classifies a failure as permanent only with conclusive evidence, such as content the supported parser cannot process or an authoritative response that the required version is permanently unavailable. Dependency loss, credential failures, and retry count alone do not meet this test.
2. Indexer durably upserts a quarantine entry keyed by trusted tenant and stable message identity, then ACKs the source delivery. If persistence fails, leave the delivery eligible for retry. If the ACK is lost, redelivery finds the existing quarantine entry and settles without creating another case.
3. An authorized operator submits a replay for a tenant and entry. Indexer checks permission for that tenant, durably records the requester, reason, and request identity, and creates a replay job in the same local commit. Repeated submissions with the same request identity return the existing job.
4. The worker leases the job and reuses the original event identity, document version, tenant, and correlation. It runs the same exact-version and conditional-write path while Ready. The durable outcome records applied, duplicate, superseded, or still quarantined. Recoverable failures remain retryable. A crash after an index commit and before recording the replay result is safe because a subsequent attempt verifies the prior effect.

<a id="int-quarantine-replay"></a>
**Recovery contract.** Indexer owns a private, authenticated, tenant-scoped replay interface that accepts a quarantine entry ID, a request identity, and an audit reason. It returns a job reference after commit. Only the Indexer worker writes its quarantine and replay state. It reads replay work locally using the same processing path and identities as live deliveries. Immutability and retention of the original input, authorization grants, operator transport, and error schema need implementation evidence. [Indexing recovery section](../../../../constraints.md), lines 7–9 · [Predecessor settlement contract](../../../../../v1/bundle/index.md#int-document-accepted)

<a id="op-lookup-index-status"></a>
### Look up index status

A tenant asks about indexing progress after upload. The receipt remains valid during lag, retries or quarantine. The query responder, receipt correlation, status source and vocabulary remain open, including how to present a terminal or replaying document. [Baseline status operation](../../../../../v1/bundle/index.md#op-lookup-index-status) · [Status blueprint](../../../../../v1/bundle/blueprint-lookup-index-status.html#op-lookup-index-status)

<a id="int-index-status"></a>
**Status contract.** The client-facing query is documented. Its owner, request key, tenant authorization, endpoint, backing state, and unavailable or stale response behavior require a contract. [Baseline status contract](../../../../../v1/bundle/index.md#int-index-status) · [Status decision](#dec-status-ownership)

## Deployment and release compatibility

Use the baseline projected public-edge ingress and private worker zones for the two services, with the broker and stores in private data zones. Tenant upload crosses the public boundary over TLS. Private worker-to-Ingestion reads are tenant-scoped and authenticated. Replay uses an authenticated operator path to Indexer. Use staging with separate identities and resources to verify the combinations below. Actual private routing, ports, TLS termination, regions and replica topology are unverified. [Projected deployment](../../../../../v1/bundle/deployment.html#svc-ingestion) · [Application design, Interactions and runtime](../../../../../v1/application.md)

| Compatibility surface | Proposed release and rollback rule |
| --- | --- |
| Accepted event, outbox and broker | Keep v1 field meanings, wire encoding, event identity, channel and subscription compatible across supported builds. Keep pending outbox rows and broker messages readable by both supported versions. Apply additive schema changes first and defer removal until old queued work and the rollback window have cleared. |
| Canonical bytes | Release the additive exact-version API and verify it on every eligible Ingestion instance and rollback image before an Indexer release relies on it. Keep the original request form available. A request with an unverified version response remains retryable. |
| Index and recovery storage | Before enabling replay, verify that supported Indexer images share the same version guard and can read and preserve quarantine/replay state. An Indexer image without the replay feature may stop taking replay jobs only if it safely leaves their durable state recoverable and preserves live write and settlement invariants. |
| Roll forward or back with a backlog | Exercise both release orders, mixed instances and both single-service rollback directions. Leave committed outbox rows, broker deliveries, version guards, quarantine entries and replay jobs durable across a downgrade. On worker shutdown, finish only work whose result can be made durable, and release the rest for redelivery or lease expiry. Resume with the compatible build. |

Establish those capabilities in independently shipped compatibility releases. Restrict production rollback targets to builds proven to honor the expanded contracts once active. The baseline gives no evidence that earlier binaries can read the expanded state, honor the version guard, or fetch exact bytes. Before activating the new behavior, verify a rollback target for each service with pre-existing queued work. A change requiring a new wire version needs a separate compatibility design. [Independent release requirement](#req-independent-releases) · [Baseline split decision](../../../../../v1/bundle/index.md#dec-ingestion-indexing)

## Operating criteria

| Service and criterion | Signal, response and recovery |
| --- | --- |
| <a id="ingestion-healthy"></a>Ingestion **Healthy** | Its event-loop heartbeat advances. A stalled loop fails health and prompts runtime recovery. |
| <a id="ingestion-ready"></a>Ingestion **Ready** | Admit uploads while the canonical store and local outbox commit path are usable. Pause admission on local persistence failure and resume when the joint commit is usable. Track relay backlogs and failures separately. Indexer outages leave this gate open. |
| <a id="indexer-healthy"></a>Indexer **Healthy** | The local loop heartbeat advances while idle, polling, or waiting for a prerequisite such as a lost credential. Dependency probes run with deadlines so they cannot block the heartbeat. A stalled heartbeat fails health and prompts runtime recovery. |
| <a id="indexer-ready"></a>Indexer **Ready** | Poll only when `SEARCH_INDEX_WRITE` authorizes the required writes, the subscription is reachable, and the index store is reachable. On any loss, stop polling, admitting buffered deliveries, and taking new replay leases. Resume after all three checks recover. Settle in-flight work only with a confirmed durable outcome. Otherwise leave it eligible for redelivery or replay lease expiry. A bytes API outage affects processing and retries. |

Track heartbeat age, readiness reason, outbox age, broker backlog and oldest delivery age, retries, quarantine and replay outcomes, and settlement errors. Alert thresholds, sample intervals, backoff parameters and retention windows are open. Rehearse each prerequisite failure separately, including credential restoration while idle and recovery after an ambiguous in-flight write. [Baseline deployment criteria](../../../../../v1/bundle/deployment.html#svc-indexer) · [Lost prerequisites section](../../../../constraints.md), lines 11–13

## Decisions

<a id="dec-ingestion-indexing"></a>
### Keep separate deployables and make rollback compatibility explicit

The baseline provisionally split the two services and left the compatibility window and upload readiness during publication outages open. The proposed release rules preserve the local receipt transaction and let accepted work wait through either service's release or rollback. This keeps separate scaling and release ownership at the cost of retaining compatible APIs and data formats for the backlog and rollback windows. Revisit if verification finds a shared authoritative writer or an invariant needing a joint transaction. [Baseline decision](../../../../../v1/bundle/index.md#dec-ingestion-indexing) · [Ingestion service](../../../../../v1/bundle/index.md#svc-ingestion) · [Indexer service](../../../../../v1/bundle/index.md#svc-indexer) · [Release requirement](#req-independent-releases)

<a id="dec-version-safe-indexing"></a>
### Bind indexing to exact bytes and an atomic version guard

The baseline used event identity and version for idempotency. Exact-version reads and stale-write behavior were open. The proposed selector and atomic projection update preserve version identity across redelivery, replay and rollback. They require version-aware retention, ordering, and storage support. Revisit the storage and API choices if those capabilities cannot be demonstrated. [Baseline bytes contract](../../../../../v1/bundle/index.md#int-document-bytes) · [Baseline write contract](../../../../../v1/bundle/index.md#int-index-upsert) · [Indexing requirement](#req-idempotent-indexing)

<a id="dec-indexing-recovery"></a>
### Own terminal recovery in Indexer

The baseline retried failed writes and had no defined terminal path. The proposed Indexer-owned quarantine keeps permanent failures durable and inspectable by tenant, while recoverable failures continue to retry. It adds protected storage, audit and a replay lifecycle. Revisit placement if the broker offers equivalent scoped durability, stable identity and authorized replay with the same settlement guarantees. [Baseline settlement](../../../../../v1/bundle/index.md#int-document-accepted) · [Baseline Indexer](../../../../../v1/bundle/index.md#svc-indexer) · [Recovery requirement](#req-indexing-recovery)

<a id="dec-worker-admission"></a>
### Separate loop progress from work admission

The baseline separated heartbeat from readiness but left probe and in-flight behavior open. The proposed checks pause polling on prerequisite loss, preserve a progressing heartbeat, and resume after recovery. Work with an uncertain outcome may be redelivered, which makes the version guard and idempotent quarantine essential. Revisit probe cadence and lease settings when recovery behavior is measured. [Baseline Indexer criteria](../../../../../v1/bundle/index.md#svc-indexer) · [Baseline indexing operation](../../../../../v1/bundle/index.md#op-index-document) · [Admission requirement](#req-worker-admission)

<a id="dec-status-ownership"></a>
### Keep status ownership open

The baseline leaves ownership provisional. Decide after confirming the lookup key, authoritative source, any status writers and the tenant-facing freshness and error contract. Ingestion-facing composition remains a candidate if correlation starts at the receipt. An Indexer-owned query remains a candidate if one scoped projection can answer the lookup. [Baseline status decision](../../../../../v1/bundle/index.md#dec-status-ownership) · [Baseline status interaction](../../../../../v1/bundle/index.md#int-index-status)

<a id="open-questions"></a>
## Evidence still needed

| Gap | Evidence that would close it |
| --- | --- |
| Status contract and writers | Tenant-facing API and receipt mapping, authoritative state or projection and its writers, authorization, freshness, and terminal/replay status behavior. |
| Exact-version bytes and secondary writers | API examples for version, tenant and correlation binding, timeout and error semantics, canonical retention and version ordering. Inspect schemas, grants, triggers, administrative writers, rebuild/backfill/delete paths and commit evidence. |
| Settlement and recovery | Broker durability, routing confirmation, retry/redelivery and ACK configuration, queue and outbox capacity/retention, and trusted tenant/message identity for already queued work. Exercise lost publish confirmation, lost consumer ACK, quarantine failure, authorized/cross-tenant replay, and concurrent replay of duplicate and older versions. |
| Production runtime and rollback | Deployment manifests, artifact versions, network routing, storage grants, liveness/readiness and recovery timings. Exercise mixed versions and each single-service rollback with a backlog, and observe upload during Indexer outage and resumption after recovery. |

[Baseline open questions](../../../../../v1/bundle/index.md#open-questions)
