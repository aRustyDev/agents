# Synthetic incident B · Delivered document remains absent from search

This timeline was constructed for the regression. The simulated environment is production, worker `idx-2`, revision `indexer-r18`. The affected request belongs to `tenant-b`. The capture covers 14:00:00–14:02:00 UTC on 2026-07-16.

<a id="delivery"></a>
## Receipt and consumer delivery

- 14:00:05 · An upload returned receipt `rcp-56` after canonical document and outbox commit for `doc-56` version `3`.
- 14:00:06 · The relay published `evt-56` as `ingest-writer` with correlation ID `corr-56`.
- 14:00:09 · Indexer logged Ready=true, an advancing local heartbeat, and success polling as `indexer-reader`. The poll returned `evt-56`, attempt `d-56a`.
- 14:00:10 · The canonical bytes read returned 200 for the named tenant and document.

<a id="write-and-settlement"></a>
## Derived write and broker settlement

- 14:00:11 · The index store rejected the `index-writer` upsert with `serialization_conflict` and rolled back its transaction for `evt-56`, attempt `d-56a`. The credential check and store reachability probe succeeded.
- 14:00:15 · The same worker logged Ready=true and a subsequent successful poll. Its heartbeat was still advancing.
- Through 14:02:00 · An unsampled broker settlement audit for `d-56a` in this window recorded no acknowledgement. The derived record for `doc-56` version `3` was absent at 14:01:00. The capture contains no later outcome for the event.
