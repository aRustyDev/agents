# Synthetic Wasm compatibility consumer plan

<a id="app-document-search"></a>

<a id="task-replay-wrangler-upgrade"></a>

## Recheck the proposed runtime

Use the command and artifact digests in the [Wrangler upgrade finding](../evaluation/index.md#finding-wrangler-upgrade) to replay both the expected failure and the restored positive.

<a id="task-check-indexer-record"></a>

## Resolve the Document Search service

Follow the [Indexer service record](../../../indexer/v1/bundle/index.md#svc-indexer) to test stable upstream record resolution in the same plan. The arithmetic Worker is a synthetic exercise independent of the Indexer implementation.
