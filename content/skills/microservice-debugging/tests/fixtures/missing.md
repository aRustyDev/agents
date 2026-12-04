# Synthetic incident C · Incomplete consumer evidence

This timeline was constructed for the regression. The simulated environment is production. The window is 15:00–15:05 UTC on 2026-07-16.

<a id="known"></a>
## Available signals

- 15:00:07 · The Ingestion API returned receipt `rcp-73` for `tenant-c`, `doc-73` version `5` following the canonical and outbox commit.
- 15:00:08 · The broker accepted publication of `evt-73` with correlation ID `corr-73` on `documents.accepted`.
- 15:01–15:05 · The subscription backlog grew from `8` to `38` and the Indexer heartbeat advanced. At 15:05 the tenant reported that the document was missing from search.

<a id="coverage"></a>
## Capture coverage

The export includes receipt and publication records, aggregate backlog counts, and heartbeat metrics. It omits per-worker readiness and prerequisite checks, poll and delivery-attempt logs, index writes, and broker settlement. There is no authorized live telemetry connection for this fixture.
