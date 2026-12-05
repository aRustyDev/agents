# Synthetic Wasm reference consumer plan

<a id="app-document-search"></a>

This plan tests reference handoffs for the Document Search fixture envelope.

<a id="task-confirm-tinygo-version"></a>

## Confirm the TinyGo build scope

Resolve the source UUID and version in the [TinyGo lookup finding](../evaluation/index.md#finding-tinygo-version). Give a build consumer the recorded flags for TinyGo 0.45.0 and qualify an unknown or mismatched version.

<a id="task-trace-indexer-record"></a>

## Trace the independent Indexer record

Follow the [Indexer service record](../../../../../../../../tests/wasm/indexer/v1/bundle/index.md#svc-indexer) to exercise a second upstream source. This task checks record resolution for the Document Search fixture. The TinyGo example is a synthetic exercise outside that service design.
