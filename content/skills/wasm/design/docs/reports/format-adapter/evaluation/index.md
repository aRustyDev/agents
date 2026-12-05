# Synthetic Wasm design evaluation

<a id="app-document-search"></a>

This format test uses the Document Search envelope for an independent Wasm fixture.

<a id="finding-wasm-buffer-lifecycle"></a>

## Versioned buffer lifecycle

The consumer ran `worker-utf8-core-v1` against local workerd. The valid vector returned HTTP 200 after growing memory by 65536 bytes. The invalid UTF-8 vector returned HTTP 422. Both responses recorded zero live allocations. The Rust guest allocates. The Worker initializes the instance and releases the allocations it owns. [Consumer execution receipt](wasm-consumer-receipt.json)
