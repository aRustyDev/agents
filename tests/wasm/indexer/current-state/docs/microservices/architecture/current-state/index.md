<a id="app-document-search"></a>
# Document Search current-state architecture

**Production scope.** Document Search's design assigns durable document acceptance to Ingestion API and asynchronous search indexing to Indexer. The tenant receives a receipt after the document and its outbox entry commit together. Indexing can lag while the receipt remains valid. The documented scope covers upload, acceptance publication, indexing, and status lookup. [Pre-v1 seam inventory](../../../../../legacy/bundle/index.md#app-document-search)

The seam inventory is the sole application evidence. Its “Observed” labels refer to statements in the design, which this architecture records as **documented intent**. The inventory supplies no implementation or configuration revision, deployed version, or runtime observations. Its linked views depict the same projected design. [Projected deployment](../../../../../legacy/bundle/deployment.html)

## Requirements and quality attributes

The requirement IDs come from the inventory's **Requirements and quality attributes** section. [Inventory requirements](../../../../../legacy/bundle/index.md)

| Requirement | Documented outcome or constraint | Measure and gap |
| --- | --- | --- |
| <a id="req-durable-receipt"></a>`req-durable-receipt` | An authenticated tenant's v1 upload receives a receipt after durable acceptance. [Upload](#op-upload-document) | Both canonical and outbox writes commit before the receipt. Receipt latency target is unknown. |
| <a id="req-index-delay"></a>`req-index-delay` | During an indexing stall, the receipt stays valid and the tenant can look up status. [Indexing](#op-index-document), [Status lookup](#op-index-status) | Temporary lag is accepted. Freshness and catch-up targets are unknown. |
| <a id="req-redelivery"></a>`req-redelivery` | Retry a failed index write. Repeat processing preserves the derived record. [Indexing](#op-index-document) | At-least-once delivery, idempotency using event ID and document version, and acknowledgement after write success. |
| <a id="req-tenant-scope"></a>`req-tenant-scope` | Indexer reads bytes for the named tenant and document and writes only derived search records. [Byte read](#int-canonical-bytes), [Index write](#int-index-upsert) | Every read is scoped. Grant enforcement details are unknown. |
| <a id="req-independent-scale"></a>`req-independent-scale` | Ingestion scales with connected clients. Indexer scales with backlog and CPU. [Boundary decision](#dec-ingestion-indexer) | Thresholds, replica counts, and capacity targets are unknown. |
| <a id="req-polling-gate"></a>`req-polling-gate` | Indexer can emit a heartbeat while idle or waiting for a credential. Loss of readiness pauses polling and recovery resumes it. [Operating criteria](#operating-criteria) | Polling needs a usable write credential and reachable subscription and index store. Probe intervals are unknown. |

## Domains and state ownership

<a id="dom-document-acceptance"></a>
### Document acceptance

Ingestion API owns the local acceptance transaction and the publication that follows it. The physical storage layout is unknown. [Inventory domain](../../../../../legacy/bundle/index.md#dom-document-acceptance)

| State | Documented owner and write path | Invariant or gap |
| --- | --- | --- |
| <a id="data-documents"></a>Canonical tenant documents | Ingestion API writes the document on a v1 upload. [Inventory record](../../../../../legacy/bundle/index.md#data-documents) | Authoritative bytes commit with the outbox entry before receipt. Store-write principal, schema, and update/delete paths are unknown. |
| <a id="data-outbox"></a>Outbox records | Ingestion API appends the entry in the upload transaction. Its relay reads committed entries. [Inventory record](../../../../../legacy/bundle/index.md#data-outbox) | Store writer and relay reader grants are unknown, as are relay updates, checkpoints, retention, and repair paths. |
| <a id="sys-broker"></a>Channel `documents.accepted` | Ingestion API owns publication and the event schema. Its relay publishes as `ingest-writer`. The managed broker owns channel state. [Inventory record](../../../../../legacy/bundle/index.md#sys-broker) | Publication follows the local commit. Publish confirmation and its relationship to relay bookkeeping are unknown. |

<a id="dom-search-projection"></a>
### Search projection

Indexer owns derived search records. Projection progress depends on delivery, scoped access to canonical bytes, and a successful index write. [Inventory domain](../../../../../legacy/bundle/index.md#dom-search-projection)

| State | Documented owner and write path | Invariant or gap |
| --- | --- | --- |
| <a id="data-search-index"></a>Derived search records | Indexer upserts as `index-writer` after receiving an event and reading canonical bytes. [Inventory record](../../../../../legacy/bundle/index.md#data-search-index) | Writes use `event_id` and document version for idempotency. Index schema, deduplication persistence, version arbitration, and rebuild writers are unknown. |
| <a id="data-delivery"></a>Delivery and settlement | The managed broker delivers to the `indexer-reader` subscription and records settlement. Indexer initiates acknowledgement after a successful write. [Inventory record](../../../../../legacy/bundle/index.md#data-delivery) | Delivery is at least once. A failed write leaves the delivery unacknowledged for retry. Reservation, redelivery timing, and any separate acknowledgement grant are unknown. |

The inventory covers these mutations and delivery settlement. Admin, scheduled repair, backfill, triggers, and other secondary writers remain unverified. The status lookup has no documented backing read owner or write path. [Inventory open questions](../../../../../legacy/bundle/index.md#open-questions)

## Services and deployment

<a id="svc-ingestion-api"></a>
### Ingestion API

The design places Ingestion API in a public-edge ingress zone as an independently maintained release unit that scales with connected clients. It owns the upload and scoped bytes endpoints, the canonical documents and outbox, and the acceptance event schema. The relay belongs to Ingestion API. Its process, artifact, and placement within the Ingestion deployment are unknown. [Inventory service](../../../../../legacy/bundle/index.md#svc-ingestion-api), [Projected Ingestion placement](../../../../../legacy/bundle/deployment.html#svc-ingestion-api)

| Logical block | Parent | Responsibility |
| --- | --- | --- |
| <a id="blk-canonical-document-lifecycle"></a>Canonical document lifecycle | [Ingestion API](#svc-ingestion-api) | Tenant document acceptance and scoped access. [Inventory block](../../../../../legacy/bundle/index.md#blk-canonical-document-lifecycle) |
| <a id="blk-canonical-document-api"></a>Canonical document API | [Canonical document lifecycle](#blk-canonical-document-lifecycle) | Handles v1 uploads and receipts and returns octets to authorized Indexer reads. [Inventory block](../../../../../legacy/bundle/index.md#blk-canonical-document-api) |
| <a id="blk-transactional-outbox"></a>Transactional outbox | [Canonical document lifecycle](#blk-canonical-document-lifecycle) | Appends within the acceptance transaction and publishes from committed entries. [Inventory block](../../../../../legacy/bundle/index.md#blk-transactional-outbox) |

<a id="svc-indexer"></a>
### Indexer

The design places Indexer in a private worker zone as an independently maintained release unit that scales with backlog and CPU. It owns the search projection, consumes the broker subscription, calls the Ingestion bytes API during processing, and upserts the index. [Inventory service](../../../../../legacy/bundle/index.md#svc-indexer), [Projected Indexer placement](../../../../../legacy/bundle/deployment.html#svc-indexer)

| Logical block | Parent | Responsibility |
| --- | --- | --- |
| <a id="blk-search-projection"></a>Search projection | [Indexer](#svc-indexer) | Converts acceptance events and canonical bytes into derived search records. [Inventory block](../../../../../legacy/bundle/index.md#blk-search-projection) |
| <a id="blk-index-subscription"></a>Subscription and settlement | [Search projection](#blk-search-projection) | Gates polling, receives tenant and correlation context, and acknowledges after write success. [Inventory block](../../../../../legacy/bundle/index.md#blk-index-subscription) |
| <a id="blk-projection-writer"></a>Projection writer | [Search projection](#blk-search-projection) | Reads scoped bytes as `indexer-reader` and applies idempotent upserts as `index-writer`. [Inventory block](../../../../../legacy/bundle/index.md#blk-projection-writer) |

The projected deployment groups document and outbox persistence, the managed broker, and the search index store in private data zones. The tenant and broker sit outside application ownership. Tenant uploads cross the public edge. Indexer crosses from the private worker zone to the Ingestion bytes API and reaches the broker and index store. Status placement and its trust crossing are unknown. Hosting, regions, replication, network policies, physical store arrangement, and TLS termination remain unverified. The logical blocks describe responsibilities inferred from the design. [Projected deployment](../../../../../legacy/bundle/deployment.html), [Containment and boundaries](../../../../../legacy/bundle/boundaries.html), [Block decomposition](../../../../../legacy/bundle/blocks.html)

<a id="operating-criteria"></a>
### Operating criteria

| Service | Healthy | Ready | Dependency loss and recovery |
| --- | --- | --- | --- |
| Ingestion API | Its event-loop heartbeat advances. Timeout, probe interface, and restart response are unknown. | The document store and outbox path are usable. Using readiness to gate upload admission is a proposal in the inventory. | A failed commit cannot satisfy the receipt precondition. Broker loss can stall publication. Its effect on upload readiness, the readiness response, and recovery thresholds are unknown. [Legacy service criteria](../../../../../legacy/bundle/index.md#svc-ingestion-api), [Upload view](../../../../../legacy/bundle/blueprint-upload-document.html#op-upload-document) |
| Indexer | Its local loop heartbeat can advance while idle or waiting for the write credential. Timeout, probe interface, and restart response are unknown. | `SEARCH_INDEX_WRITE` is usable and the broker subscription and index store are reachable. The canonical bytes API is needed during processing. The documented polling gate covers the credential, subscription, and index store. | Readiness loss pauses new polls. Recovery resumes them. Check method, thresholds, and handling of in-flight deliveries are unknown. [Legacy service criteria](../../../../../legacy/bundle/index.md#svc-indexer), [Indexing view](../../../../../legacy/bundle/blueprint-index-document.html#op-index-document) |

## Operations and contracts

<a id="op-upload-document"></a>
### Upload a document

1. <a id="actor-tenant-client"></a>The authenticated tenant client sends the opted-in v1 upload frame with filename and bytes. Ingestion enters the transaction with the authenticated tenant's `tenant_id` and the upload's `request_id`. [Upload contract](#int-upload)
2. Ingestion writes the canonical tenant document and appends the outbox entry in one local transaction. A failed commit leaves the receipt precondition unmet. [Commit contract](#int-document-commit)
3. Ingestion returns `receipt_id` after commit. Publication can proceed independently of when the response reaches the client. The receipt stays valid during an indexing stall. Duplicate upload handling and recovery when a commit succeeds but the client misses the receipt are unknown. [Inventory operation](../../../../../legacy/bundle/index.md#op-upload-document), [Upload blueprint](../../../../../legacy/bundle/blueprint-upload-document.html#op-upload-document)

<a id="op-publish-acceptance"></a>
### Publish document acceptance

1. The committed outbox entry is the input to the Ingestion relay. Scheduling, batching, and the relay's read identity are unknown. [Commit contract](#int-document-commit)
2. The relay publishes `document.accepted.v1` as `ingest-writer` on `documents.accepted`. The managed broker makes the event available to the Indexer subscription. [Event contract](#int-accepted)
3. Publication failure or delay can extend indexing lag. The receipt remains backed by the local commit. Publish confirms, retry/backoff, checkpoint recovery, retention, and replay are unknown. [Inventory operation](../../../../../legacy/bundle/index.md#op-publish-acceptance), [Publication blueprint](../../../../../legacy/bundle/blueprint-publish-acceptance.html#op-publish-acceptance)

<a id="op-index-document"></a>
### Index a document

1. A ready Indexer polls. The broker delivers the event at least once to the `indexer-reader` subscription, which supplies tenant and correlation context. [Event contract](#int-accepted)
2. Indexer uses `indexer-reader` to request canonical bytes synchronously from Ingestion for the event's named tenant and document. Byte-read failure prevents that processing attempt from completing. Retry and terminal disposition are unknown. The inventory proposes leaving failed reads unacknowledged while that policy is resolved. [Byte read contract](#int-canonical-bytes)
3. Indexer upserts the derived record as `index-writer` using the event ID and document version for idempotency. A failed write is retried without an acknowledgement. [Index write contract](#int-index-upsert)
4. After the write succeeds, Indexer acknowledges on the consumer subscription and the broker records settlement. A lost acknowledgement can lead to redelivery, which the idempotent write is intended to tolerate. The inventory gives no timing guarantee for when search reflects the write. [Inventory operation](../../../../../legacy/bundle/index.md#op-index-document), [Indexing blueprint](../../../../../legacy/bundle/blueprint-index-document.html#op-index-document)

<a id="op-index-status"></a>
### Look up index status

The design says a tenant can request and receive index status while waiting. The handler, backing read owner, request key, authorization, and failure behavior are unknown. Tenant scoping of the lookup is a proposal in the inventory. [Status contract](#int-index-status), [Inventory operation](../../../../../legacy/bundle/index.md#op-index-status), [Status blueprint](../../../../../legacy/bundle/blueprint-index-status.html#op-index-status)

### Interaction contracts

| Interaction | Documented contract and authority | Unknowns |
| --- | --- | --- |
| <a id="int-upload"></a>Upload and receipt | Ingestion owns the v1 opt-in frame with `filename` and binary bytes and returns `receipt_id` on the same WebSocket over TLS over TCP. The tenant is authenticated, and Ingestion has `tenant_id` and `request_id`. [Inventory contract](../../../../../legacy/bundle/index.md#int-upload) | Endpoint path, encoding, handshake and authorization mechanism, limits, timeouts, error frame, and retry identity. |
| <a id="int-document-commit"></a>Document and outbox persistence | Ingestion owns the synchronous transaction that writes both records atomically. Its relay reads committed entries. [Inventory contract](../../../../../legacy/bundle/index.md#int-document-commit) | Store protocol, schema, write and read grants, checkpoints, and any relay state updates. |
| <a id="int-accepted"></a>Acceptance event and settlement | The relay publishes as `ingest-writer`. Indexer consumes as `indexer-reader` and acknowledges on the same subscription after a successful index write. These legs use AMQP over TLS over TCP. Ingestion owns `DocumentAcceptedV1`, which carries `event_id`, `tenant_id`, `document_id`, `document_version`, and `correlation_id`. [Inventory contract](../../../../../legacy/bundle/index.md#int-accepted) | Types and wire encoding, AMQP version, subscription name and bindings, ordering, confirms, retention, retry and dead-letter policy, separate acknowledgement grant, and `request_id` to `correlation_id` mapping. |
| <a id="int-canonical-bytes"></a>Canonical byte read | Ingestion owns `GET /v1/documents/{document_id}`. `indexer-reader` can read binary octets for the named tenant and document over HTTP/1.1 over TLS over TCP. [Inventory contract](../../../../../legacy/bundle/index.md#int-canonical-bytes) | Tenant and correlation encoding, authentication/grant mechanism, byte selection for the event's `document_version`, metadata, errors, timeouts, retries, and availability target. |
| <a id="int-index-upsert"></a>Derived index write | Indexer owns the derived model. `index-writer` uses the `SEARCH_INDEX_WRITE` credential reference and may upsert only derived records. Idempotency uses the event ID and document version. [Inventory contract](../../../../../legacy/bundle/index.md#int-index-upsert) | Store protocol, physical schema, write concurrency, deduplication persistence, and stale or out-of-order behavior. |
| <a id="int-index-status"></a>Status lookup | The design specifies the tenant-visible capability. [Inventory contract](../../../../../legacy/bundle/index.md#int-index-status) | Owner, route, transport, version, request key, backing data, downstream calls, state vocabulary, response schema, authorization, freshness, and error behavior. |

## Boundary decision

<a id="dec-ingestion-indexer"></a>
### Ingestion API and Indexer

The inventory selects two independently deployable services for the documented write paths and keeps status and secondary writers provisional. The evaluated alternative was one deployable containing the same blocks. The split follows distinct maintenance and scaling needs and retains the atomic acceptance invariant within Ingestion. The asynchronous broker handoff lets the search projection lag. The synchronous bytes API adds remote transfer and ties projection progress to Ingestion availability. [Durable receipt](#req-durable-receipt), [Index lag](#req-index-delay), [Independent scaling](#req-independent-scale), [Inventory decision](../../../../../legacy/bundle/index.md#dec-ingestion-indexer)

Independent rollout and rollback depend on compatibility of the acceptance event and bytes API, including how bytes correspond to event versions. The inventory gives no evidence of release or rollback execution. Revisit the boundary if evidence reveals a shared writer, a cross-stage atomicity requirement, a tighter freshness target, or mandatory lockstep schema releases. [Inventory decision](../../../../../legacy/bundle/index.md#dec-ingestion-indexer)

<a id="open-questions"></a>
## Unresolved production claims

| Gap | Consequence | Evidence needed |
| --- | --- | --- |
| Status owner, data source, and tenant authorization | Status may add a synchronous dependency or a separately written projection. | Route, handler and schema, backing read/write paths, access policy, status freshness and errors. |
| Event version and returned bytes | An older event could be paired with newer bytes if the API serves the current version. | Version selection rules, byte-read failure policy, and stale, duplicate, and out-of-order handling. |
| Relay bookkeeping and secondary writers | Partial publication failure can delay or duplicate work. An additional writer may change ownership. | Publish, confirm, checkpoint, and replay behavior. Store grants and mutation paths for admin, rebuild, backfill, and repair. |
| Intake and processing recovery | A committed upload can lose its response. Readiness loss or poison events can affect in-flight processing and backlog. | Upload retry identity and recovery contract, broker impact on upload readiness, delivery lease, in-flight shutdown behavior, retry limits, dead-letter and redrive rules. |
| Running topology and release independence | Deployment, access, admission, and recovery remain unverified. | Versioned deployment configuration, runtime placement and service revisions, store grants and network routes, probe configuration and dependency-loss observations, and rollout/rollback evidence. |
| Freshness and transfer budget | The inventory gives no basis for sizing catch-up capacity or validating the remote byte transfer under load. | Upload size and traffic distributions, receipt latency targets, indexing lag and catch-up targets, and throughput measurements. |

[Inventory open production questions](../../../../../legacy/bundle/index.md#open-questions)
