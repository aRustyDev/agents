# Synthetic Wasm artifact consumer plan

<a id="app-document-search"></a>

<a id="task-verify-replacement"></a>

## Verify the replacement at the loader boundary

Use the inventory and digest in the [compatible replacement finding](../evaluation/index.md#finding-compatible-replacement). Invoke `answer` with the recorded input and check the result. Verify that the renamed control is rejected.

<a id="task-trace-indexer"></a>

## Resolve the independent Indexer record

Follow the [Indexer service record](../../../../../../../../tests/wasm/indexer/v1/bundle/index.md#svc-indexer) to exercise a second upstream bundle. This task checks record resolution in the published Document Search snapshot. The synthetic Wasm exercise uses a separate fixture.
