# Synthetic incident A · Search lag after an upload

This timeline was constructed for the regression. The simulated environment is production. One tenant reported that an accepted document remained absent from search during the window. The number of other affected tenants and the final search visibility are unknown. All timestamps are UTC on 2026-07-16. All Indexer entries are from worker `idx-1`, revision `indexer-r18`.

<a id="receipt"></a>
## Upload and publication

- 13:00:05 · The Ingestion API completed the canonical document and outbox commit and returned receipt `rcp-42` for request `req-42`, tenant `tenant-a`, document `doc-42` version `7`.
- 13:00:06 · The relay published `evt-42` with correlation ID `corr-42` as `ingest-writer`. The broker recorded the event in `documents.accepted`.

<a id="worker"></a>
## Worker and backlog

- 12:59:55 · Indexer recorded a successful poll as `indexer-reader`.
- 13:00:10 · The worker reported `SEARCH_INDEX_WRITE` credential validation failure. Its gate check reported the broker subscription and index store reachable and changed Ready to false with reason `write-credential-unusable`. The poll loop logged admission paused.
- 13:00:20–13:04:00 · Local-loop heartbeat counter advanced from `504` to `742`. The broker subscription backlog rose from `2` to `63`. The poll audit for `idx-1` recorded zero polls during the pause.
- 13:04:10 · A successful credential check changed Ready to true. The worker logged polling resumed.
- 13:04:11 · A poll as `indexer-reader` returned `evt-42`, delivery `d-42`. This capture ends at delivery.
