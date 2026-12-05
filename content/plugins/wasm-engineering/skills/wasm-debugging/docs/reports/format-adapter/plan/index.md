# Synthetic Wasm debugging consumer plan

<a id="app-document-search"></a>

This adapter exercises v1 planning handoffs using the Document Search fixture envelope.

<a id="task-replay-worker-import"></a>

## Replay the confirmed import repair

Use the receipt in the [Worker import finding](../evaluation/index.md#finding-worker-import) to replay the failing entry point and the correction with the same guest SHA-256.

<a id="task-follow-indexer-record"></a>

## Resolve the Indexer service record

Follow the [Indexer service record](../../../../../../../../tests/wasm/indexer/v1/bundle/index.md#svc-indexer) as a separate upstream source. This task checks record resolution in Document Search. The Wasm exercise is synthetic and makes no claim about the Indexer implementation.
