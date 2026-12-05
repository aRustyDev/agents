<a id="app-document-search"></a>
# Document Search diagnosis · Indexer stopped polling

On 2026-07-16, one tenant in a simulated production incident reported that an accepted document was absent from search. The supplied capture spans 12:59:55–13:04:11 UTC and covers Indexer worker `idx-1` on revision `indexer-r18`. **Confirmed in the synthetic capture:** a failed `SEARCH_INDEX_WRITE` check made this worker unready and paused polling. The worker remained healthy by the local-loop heartbeat criterion. Polling recovered and returned the event. The credential failure’s underlying trigger, the final search outcome, and the wider tenant impact remain unknown. [Incident evidence](../incident.md)

The baseline describes production design behavior and provides no deployed revision mapping. Its contract fits the simulated environment and the behavior shown for `indexer-r18`. The receipt establishes acceptance and remains valid during indexing lag. The baseline gives no search freshness target, and the incident provides no exact time for the tenant’s search. [Production seam baseline](../seams/index.md#app-document-search) · [Acceptance and eventual indexing requirements](../seams/index.md#req-eventual-index)

## Expected path

Ingestion owns the canonical document and outbox writes and returns the receipt after both commit. Its outbox relay publishes as `ingest-writer` and the managed broker owns the channel and settlement state. The ready Indexer consumes as `indexer-reader`, uses that principal to fetch canonical bytes scoped to the event’s tenant and document, then upserts the derived record as `index-writer`, using the event ID and document version for idempotence. The Indexer acknowledges as `indexer-reader` after a successful write. Failed writes are retried, and unsettled deliveries may be replayed. [Upload operation](../seams/index.md#op-upload-document) · [Write ownership](../seams/index.md#data-canonical-documents) · [Index operation](../seams/index.md#op-index-document) · [Publication and settlement contract](../seams/index.md#int-document-accepted) · [Derived search ownership](../seams/index.md#data-derived-search) · [Broker settlement ownership](../seams/index.md#data-broker-settlement)

## Timeline

All entries are synthetic, with timestamps shown to the second in UTC. Clock skew and trace sampling coverage are unknown.

| Time | Boundary and correlation | Evidence and result |
| --- | --- | --- |
| 12:59:55 | Indexer admission | `idx-1` polled successfully as `indexer-reader`, prior to this document’s publication. [Worker capture](../incident.md#worker) |
| 13:00:05 | Upload acceptance | Ingestion committed the document and outbox and returned `rcp-42` for `req-42`, `tenant-a`, `doc-42` v7. [Upload capture](../incident.md#receipt) |
| 13:00:06 | Broker publication | The broker recorded `evt-42` with `corr-42` on `documents.accepted`, published by `ingest-writer`. This is the last verified successful event boundary before the pause. Event-specific delivery coverage between publication and gate closure is unspecified. [Publication capture](../incident.md#receipt) |
| 13:00:10 | Indexer readiness gate | First evidenced failing boundary. Credential validation failed and Ready became false with reason `write-credential-unusable`. The gate reported broker subscription and index store reachable, and the worker logged admission paused. [Worker capture](../incident.md#worker) |
| 13:00:20–13:04:00 | Process health, polling, and backlog | Heartbeat advanced from 504 to 742. The worker’s poll audit recorded zero polls during the pause. Subscription backlog rose from 2 to 63, a subscription-level signal. [Worker capture](../incident.md#worker) |
| 13:04:10–13:04:11 | Readiness recovery and delivery | Credential validation succeeded, Ready became true, and polling resumed. The next recorded poll as `indexer-reader` returned `evt-42` as `d-42`, 4 minutes 5 seconds after publication by the supplied timestamps. The capture ends at delivery. [Worker capture](../incident.md#worker) |

<a id="finding-indexer-admission"></a>
## Credential validation paused Indexer admission

**Evidence.** The Indexer’s design gates polling on a usable write credential and reachable broker subscription and index store. For the affected worker, the gate named the credential failure, the poll audit showed the pause, and successful validation preceded resumed polling and delivery. The advancing heartbeat independently shows local-loop progress. [Indexer Healthy and Ready criteria](../seams/index.md#svc-indexer) · [Indexer deployment criteria](../seams/deployment.html#svc-indexer) · [Worker capture](../incident.md#worker)

**Conclusion · Confirmed.** Credential validation caused the polling pause for `idx-1` in the fixture. That pause accounts for the evidenced admission delay. The underlying credential trigger is provisional. Publication stall is ruled out for `evt-42` by the broker record. Process stall and dependency reachability are weaker explanations for the pause given the heartbeat and contemporaneous gate results. A transient dependency failure between checks remains possible. Subscription-wide attribution would require per-worker evidence.

**Verification · Fixture review completed.** The supplied trace shows the recovery pass through resumed polling and delivery. To distinguish an expired, rotated, or misconfigured credential from a validator failure, inspect `idx-1` / `indexer-r18` gate and credential-provider records around 13:00:10 and 13:04:10 UTC. Compare validation error subtype and credential version or refresh events without collecting secret values. If dependency reachability is in doubt, check the broker session and index-store probe results at the same transitions. Dependency failure correlated with a gate transition would support a concurrent cause. These records were unavailable.

**Follow-up.** After identifying the trigger, correct the affected credential provisioning or validation path. In a controlled run with broker and store reachable, enqueue an event, make the test credential unusable, then restore it. Pass if the heartbeat advances throughout, Ready becomes false with the credential reason, the poll audit stays at zero while unready, and Ready and delivery return after restoration. Continued polling while unready, a stalled heartbeat, or failure to resume with all prerequisites restored fails the check. The controlled run was not performed.

<a id="finding-indexer-processing"></a>
## Processing and search recovery remain unverified

**Evidence.** The capture stops when `d-42` is delivered. Canonical bytes retrieval, the derived write, broker acknowledgement, and search visibility have no capture coverage. A downstream failure remains possible after delivery, while the gate and poll audit explain the earlier pause. [Worker capture](../incident.md#worker) · [Scoped bytes contract](../seams/index.md#int-canonical-bytes) · [Index write contract](../seams/index.md#int-index-store) · [Delivery safety requirement](../seams/index.md#req-delivery-safety)

**Conclusion · Provisional.** The supplied evidence establishes recovery through delivery. Processing, settlement, and search visibility after delivery are unknown.

**Verification · Pending evidence.** Starting at 13:04:11 UTC, query consumer logs, Ingestion bytes traces, index-store write records, and broker settlement records for `evt-42`, `corr-42`, and `d-42`. Track any retry under its own delivery ID for `tenant-a` / `doc-42` v7. Pass if the scoped bytes read returns usable bytes for v7, `index-writer` durably upserts the correct version, and `indexer-reader` acknowledges that attempt only after the successful write. Check the tenant’s search separately for the document. A failed read or write, early acknowledgement, or absent search result after verified projection availability fails the corresponding check. Missing telemetry leaves that stage unverified.

**Follow-up.** If the attempt failed, trace the first failing step and subsequent redelivery. In the controlled run, induce a failed upsert and verify retry without premature acknowledgement, then replay the same event after a successful write and confirm the projection remains correct. If write and settlement succeeded but the tenant still cannot find the document, trace the search read for that tenant and version.
