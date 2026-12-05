# Document Search refactor constraints

## Independent releases

The Ingestion API and Indexer must be independently deployable and reversible while accepted documents remain queued. Preserve the upload receipt after the document and outbox entry commit. An Indexer outage must leave upload acceptance available.

## Indexing recovery

A permanently unindexable message must enter durable, tenant-scoped quarantine. Routine retries must continue for recoverable failures. Preserve acknowledgement after a successful index write on the normal path. Support authorized replay without applying duplicate or stale index versions.

## Lost prerequisites

Keep the Indexer Healthy while its local loop progresses, including during idle periods or credential loss. Ready must require a usable `SEARCH_INDEX_WRITE`, a reachable subscription, and a reachable index store. Pause polling when any prerequisite is lost and resume after recovery.
