<a id="app-document-search"></a>
# Document Search architecture evaluation

Retain the proposed Ingestion API and Indexer split. Ingestion can commit a canonical document and its outbox entry together, and Indexer can scale for backlog and CPU while an issued receipt stays valid. Before production approval, define the tenant-facing status lookup, bind indexing to the accepted document version, and specify recovery from publication and processing failures. [Seam decision](../../../../../v1/bundle/index.md#dec-ingestion-indexing) · [Durable receipt](../../../../../v1/bundle/index.md#req-durable-receipt) · [Asynchronous freshness](../../../../../v1/bundle/index.md#req-asynchronous-freshness)

The review covers the production-target design for upload and receipt, outbox publication, indexing and settlement, and status lookup. The supplied v1 seam inventory and the application design it cites are the evidence. Production placement is projected. Source revision, implementation, live topology, and runtime behavior remain unverified. [Supplied seam inventory](../../../../../v1/bundle/index.md#app-document-search) · [Application design](../../../../../v1/application.md) · [Projected deployment](../../../../../v1/bundle/deployment.html)

The projected public-edge Ingestion API and private Indexer share a broker handoff and depend on private data services. Each indexed delivery also requires a synchronous bytes read from the worker zone to Ingestion. Measure document transfer size and fetch latency against the agreed indexing freshness target. Revisit the split if the remote read exceeds that target or a newly evidenced invariant requires atomic writes across both services. [Projected deployment](../../../../../v1/bundle/deployment.html#int-document-bytes) · [Split decision](../../../../../v1/bundle/index.md#dec-ingestion-indexing)

## Ratings

**Score 4 of 8 across 4 of 4 dimensions.** Each dimension partially meets the design criteria. The scores assess the supplied design.

| Dimension | Rating | Basis |
| --- | --- | --- |
| Boundary and data ownership | **1 of 2** | The design assigns canonical documents, the outbox, and event publication to Ingestion, derived writes to Indexer, and delivery settlement state to the broker. Status authority is unassigned and maintenance writers are unverified. [Ingestion ownership](../../../../../v1/bundle/index.md#dom-ingestion) · [Index ownership](../../../../../v1/bundle/index.md#dom-search-indexing) · [Status decision](../../../../../v1/bundle/index.md#dec-status-ownership) |
| Contracts and failure behavior | **1 of 2** | Upload commit order, v1 event fields, the scoped bytes read, and post-write ACK are defined. Version binding, partial-failure recovery, and the status contract are incomplete. [Upload contract](../../../../../v1/bundle/index.md#int-upload-v1) · [Accepted-event contract](../../../../../v1/bundle/index.md#int-document-accepted) · [Bytes contract](../../../../../v1/bundle/index.md#int-document-bytes) · [Status contract](../../../../../v1/bundle/index.md#int-index-status) |
| Independent deployment | **1 of 2** | The design proposes separate deployables, maintainers, build pipelines, and scaling drivers. It leaves mixed-version compatibility and independent rollback undefined across the broker, bytes API, and stored data. [Split decision](../../../../../v1/bundle/index.md#dec-ingestion-indexing) · [Projected deployment](../../../../../v1/bundle/deployment.html) |
| Operability | **1 of 2** | Both services have distinct Healthy and Ready criteria, and the worker has a polling pause and resume rule. Detection thresholds, in-flight handling, and recovery procedures for an indexing stall are missing. [Ingestion criteria](../../../../../v1/bundle/index.md#svc-ingestion) · [Indexer criteria](../../../../../v1/bundle/index.md#svc-indexer) · [Indexing blueprint](../../../../../v1/bundle/blueprint-index-document.html#op-index-document) |

## Operation traces

<a id="op-upload-document"></a>
**Upload document.** An authenticated tenant opts in to a v1 WebSocket upload over TLS with filename and bytes. Ingestion accepts the tenant and request context, commits the canonical document and outbox entry together, then returns `receipt_id`. A failed commit precludes a successful receipt. A lost reply can leave the tenant uncertain whether the document committed. [Upload operation](../../../../../v1/bundle/index.md#op-upload-document) · [Upload blueprint](../../../../../v1/bundle/blueprint-upload-document.html#op-upload-document)

<a id="op-index-document"></a>
**Index document.** The Ingestion relay publishes `document.accepted.v1` to `documents.accepted` as `ingest-writer` over AMQP/TLS. The broker delivers at least once. A Ready Indexer consumes as `indexer-reader`, fetches tenant-scoped canonical bytes via `GET /v1/documents/{document_id}` over TLS, and uses event ID and document version for an idempotent derived upsert as `index-writer`. A failed write is retried. After a successful write, Indexer sends ACK and the broker settles the delivery. A lost ACK can yield redelivery. A processing stall can delay searchability while the receipt stays valid. [Index operation](../../../../../v1/bundle/index.md#op-index-document) · [Indexing blueprint](../../../../../v1/bundle/blueprint-index-document.html#op-index-document) · [Broker settlement ownership](../../../../../v1/bundle/index.md#data-broker-delivery)

<a id="op-lookup-index-status"></a>
**Look up index status.** The tenant is meant to check progress while waiting. The request key, responder, backing state, and response on a stalled pipeline remain open. The receipt carries `receipt_id` and the event carries tenant, document, version, event, and correlation IDs. The design gives no mapping between a receipt and a specific indexing result. [Status operation](../../../../../v1/bundle/index.md#op-lookup-index-status) · [Status blueprint](../../../../../v1/bundle/blueprint-lookup-index-status.html#op-lookup-index-status) · [Accepted-event contract](../../../../../v1/bundle/index.md#int-document-accepted)

## Findings and recommended revisions

### Before production approval

<a id="finding-status-authority"></a>
#### Assign ownership of the tenant-facing status lookup

**High · Boundary and data ownership, contracts and failure behavior.** Status while waiting is a user-visible requirement. The design leaves the responder, lookup key, data source, and failure responses open. A tenant may have a valid receipt while being unable to tell whether indexing is pending, has succeeded for that upload, or cannot be checked.

Choose an API owner and an authoritative source for each status. One candidate is for Ingestion to resolve a tenant-scoped receipt to a document and version, with Indexer providing the projection result. If Indexer can answer from one scoped record, evaluate assigning it the query directly. Specify who writes any materialized status, when completion becomes visible, and how pending, terminal failure, missing, stale, and unavailable results are distinguished. Verify lookup during an Indexer outage, successful recovery for the same receipt, and a denied cross-tenant lookup. [Asynchronous freshness](../../../../../v1/bundle/index.md#req-asynchronous-freshness) · [Ingestion API](../../../../../v1/bundle/index.md#svc-ingestion) · [Indexer](../../../../../v1/bundle/index.md#svc-indexer) · [Status contract](../../../../../v1/bundle/index.md#int-index-status) · [Status ownership decision](../../../../../v1/bundle/index.md#dec-status-ownership)

<a id="finding-version-binding"></a>
#### Bind canonical bytes and derived writes to the accepted version

**High · Contracts and failure behavior.** `DocumentAcceptedV1` carries `document_version`, while the bytes contract names the tenant and document and leaves version selection unspecified. If a document changes before a delayed event is processed, Indexer could write bytes from a different version. Duplicate suppression by event ID alone also leaves the behavior of distinct events arriving out of order undefined.

Specify a tenant/document/version-bound fetch, verify the returned version before writing, and align version availability with the replay window. Define the outcome for an unavailable or superseded version. Specify whether the index represents the latest version or retains versioned records. For a latest-version projection, enforce a version guard and make duplicate detection and the derived update atomic or equivalent under crash and concurrency. Verify out-of-order delivery, a version mismatch, and redelivery after write success and ACK loss. [Indexer](../../../../../v1/bundle/index.md#svc-indexer) · [Idempotent indexing](../../../../../v1/bundle/index.md#req-idempotent-indexing) · [Tenant scope](../../../../../v1/bundle/index.md#req-tenant-scope) · [Bytes contract](../../../../../v1/bundle/index.md#int-document-bytes) · [Index upsert](../../../../../v1/bundle/index.md#int-index-upsert) · [Split decision](../../../../../v1/bundle/index.md#dec-ingestion-indexing)

<a id="finding-delivery-recovery"></a>
#### Define durable recovery from publication through settlement

**High · Contracts and failure behavior, operability.** The joint commit secures the receipt and the consumer ACK follows the write. The design leaves publisher confirmation, outbox cleanup, fetch timeouts, retry exhaustion, and redrive unspecified. A stalled relay or repeatedly failing delivery could leave accepted work pending indefinitely.

Have Ingestion retain committed outbox work until confirmed publication and reuse the event ID on a retry after an uncertain confirmation. Have Indexer classify transient and terminal processing failures, bound retry with backoff, and retain failed work with a routing, inspection, and replay policy that preserves the success ACK rule. Document retention, recovery ownership, and settlement of in-flight work when readiness is lost. Verify relay failure around confirmation, bytes and store outages, replay of a terminal failure, and redelivery after a lost ACK. [Ingestion API](../../../../../v1/bundle/index.md#svc-ingestion) · [Indexer](../../../../../v1/bundle/index.md#svc-indexer) · [Outbox ownership](../../../../../v1/bundle/index.md#data-ingestion-outbox) · [Accepted-event contract](../../../../../v1/bundle/index.md#int-document-accepted) · [Bytes contract](../../../../../v1/bundle/index.md#int-document-bytes) · [Split decision](../../../../../v1/bundle/index.md#dec-ingestion-indexing)

### Before independent rollout

<a id="finding-release-compatibility"></a>
#### Demonstrate mixed-version rollout and rollback

**Medium · Independent deployment.** Separate build pipelines and projected runtime zones support the split. Queued events, the synchronous bytes call, and persisted data can still couple deploy and rollback order. Artifact versions, compatibility rules, and migration behavior are unknown.

Name the release artifacts and owners, including the relay placement within Ingestion. Define producer and consumer compatibility for queued and replayed events and for the bytes API across the supported version window. Record compatible data migrations, rollout order where required, and rollback with persisted records. Exercise old and new Ingestion/Indexer combinations and rolling back each service with a backlog in staging. Include the status contract once assigned. [Ingestion API](../../../../../v1/bundle/index.md#svc-ingestion) · [Indexer](../../../../../v1/bundle/index.md#svc-indexer) · [Accepted-event contract](../../../../../v1/bundle/index.md#int-document-accepted) · [Bytes contract](../../../../../v1/bundle/index.md#int-document-bytes) · [Split decision](../../../../../v1/bundle/index.md#dec-ingestion-indexing)

<a id="finding-admission-and-stall-detection"></a>
#### Specify admission transitions and detect stalled indexing

**Medium · Operability.** Ingestion is **Healthy** while its event-loop heartbeat advances and **Ready** while its document store and outbox path are usable. Indexer is **Healthy** while its local loop advances, including while idle or waiting for `SEARCH_INDEX_WRITE`. It is **Ready** to poll with a usable credential and a reachable subscription and index store. Readiness loss pauses polling and recovery resumes it. The scoped bytes API is a processing dependency whose failure can stall work while the listed polling prerequisites still pass.

Set heartbeat thresholds and responses. Define how Ingestion handles new uploads on existing WebSockets during loss of readiness, whether broker loss changes admission, and the conditions for resuming. For Indexer, define in-flight behavior on gate loss and the retry or pause rule for bytes API outages. Agree on indexing freshness and recovery targets, and alert on old unpublished outbox work, old unindexed deliveries, or lack of successful writes while backlog exists. Use tenant-safe correlation across receipt, publish, delivery, fetch, write, and ACK to diagnose a stall. [Worker admission requirement](../../../../../v1/bundle/index.md#req-worker-admission) · [Ingestion criteria](../../../../../v1/bundle/index.md#svc-ingestion) · [Indexer criteria](../../../../../v1/bundle/index.md#svc-indexer) · [Bytes contract](../../../../../v1/bundle/index.md#int-document-bytes) · [Split decision](../../../../../v1/bundle/index.md#dec-ingestion-indexing)

<a id="finding-writer-verification"></a>
#### Verify write authority outside the main workflow

**Medium · Boundary and data ownership.** The documented paths allocate canonical and outbox writes to Ingestion and derived writes to Indexer. Store grants, triggers, maintenance writers, and actual transaction boundaries remain unverified. A migration, repair, or backfill that bypasses these paths could invalidate the write invariants or require coordinated releases.

Obtain the schemas, transaction path, grants, trigger and scheduled-job inventories, and administrative, rebuild, backfill, and delete paths. Assign each writer to an owner and verify that the joint document/outbox commit and Indexer’s derived-only authority hold for the supported workflows. [Ingestion ownership](../../../../../v1/bundle/index.md#dom-ingestion) · [Index ownership](../../../../../v1/bundle/index.md#dom-search-indexing) · [Persistence contract](../../../../../v1/bundle/index.md#int-ingestion-store) · [Split decision](../../../../../v1/bundle/index.md#dec-ingestion-indexing)

<a id="finding-upload-retry"></a>
#### Define the retry contract after an uncertain upload

**Medium · Contracts and failure behavior.** The v1 reply follows the commit, and the upload context includes a request ID. The design leaves the meaning of a retry after a lost reply unspecified. A tenant retry can create a second accepted document and outbox entry if each attempt is treated as a new upload.

Define whether and how a retry can recover the original receipt. If retries are idempotent, specify the stable tenant-scoped key, how it relates to `request_id`, and what happens when the key is reused with different content. Verify both a failed commit and a committed upload whose reply is lost. [Ingestion API](../../../../../v1/bundle/index.md#svc-ingestion) · [Durable receipt requirement](../../../../../v1/bundle/index.md#req-durable-receipt) · [Upload contract](../../../../../v1/bundle/index.md#int-upload-v1) · [Split decision](../../../../../v1/bundle/index.md#dec-ingestion-indexing)
