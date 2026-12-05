# Synthetic Wasm consumer plan

<a id="app-document-search"></a>

This plan uses the Document Search envelope to test source links for a synthetic Wasm exercise.

<a id="task-check-wasm-handoff"></a>

## Run the boundary vectors

Replay the two vectors using the versioned contract and receipt in the [buffer lifecycle finding](../evaluation/index.md#finding-wasm-buffer-lifecycle). Confirm which side initializes, allocates, and releases on each path.

<a id="task-trace-indexer-record"></a>

## Trace the Document Search handoff

Resolve the [Indexer service record](../../../../../../../../tests/wasm/indexer/v1/bundle/index.md#svc-indexer) as the plan's second source. Carry the native Indexer record ID through the handoff. The synthetic ABI evidence applies to the independent Wasm fixture.
