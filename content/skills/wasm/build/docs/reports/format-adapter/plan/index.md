# Synthetic Wasm integration plan

<a id="app-document-search"></a>

The Wasm exercise is synthetic and independent of the Document Search implementation.

<a id="task-check-reactor-package"></a>

## Verify the integration inputs

Recompute the guest and glue digests and confirm `add(i32, i32) -> i32` from the [build finding](../evaluation/index.md#finding-tinygo-reactor-package) before wiring the package into a Worker.

<a id="task-confirm-indexer-record"></a>

## Trace the independent Indexer handoff

Resolve the [Indexer service record](../../../../../../../../tests/wasm/indexer/v1/bundle/index.md#svc-indexer) to verify a second source in the planning handoff.
