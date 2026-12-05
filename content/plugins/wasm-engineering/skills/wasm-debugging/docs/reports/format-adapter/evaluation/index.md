# Synthetic Wasm debugging evaluation

<a id="app-document-search"></a>

This exercise uses the Document Search fixture envelope. The local Wasm example is independent of the Indexer implementation.

<a id="finding-worker-import"></a>

## Worker linking fails on an import field mismatch

The core guest with SHA-256 `ea8c2b5365545435cce1001f182df11939ced3bb70512c8397361ba31ecc6549` requires `fixture.increment`. The loader supplied `fixture.next`, and the Worker test exited 1 with `LinkError: WebAssembly.Instance(): Import #0 "fixture" "increment": function import requires a callable`. Renaming the loader field made the original entry point exit 0 and return `42`. The Node control returned the same value. The v1 receipt has SHA-256 `50939d1564f1577926ae2847d5adefaf8bacebbfeedb36a74430a4c071a6815b`. [Wasm diagnostic evidence](diagnostic.json)
