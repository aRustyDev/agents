# Synthetic Wasm rollback consumer plan

<a id="app-document-search"></a>

<a id="task-read-after-restore"></a>

## Verify retained state after restoring A

Use the [rollback finding](../evaluation/index.md#finding-restored-a-reads-b) to match A's bytes and read the recorded key through A. Compare the returned value with the recorded D1 row.

<a id="task-trace-indexer"></a>

## Resolve the native Indexer handoff

Follow the [Indexer service record](../../../../../../../../tests/wasm/indexer/v1/bundle/index.md#svc-indexer) to locate the Indexer owner's operating criteria in the verified Document Search bundle. This separate task tests the second source link.
