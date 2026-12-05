# Synthetic Wasm rollback evaluation

<a id="app-document-search"></a>

This synthetic local workerd rehearsal uses the Document Search envelope for the format test. The Rust Worker is an independent fixture.

<a id="finding-restored-a-reads-b"></a>

## Restored A reads the write from B

A served the retained record from the discovery run with Wasm SHA-256 `37707bee6d5dbae53efab08aad56bdb2e6c29fdfde0657b2efa13d42a628be28`. Its HTTP read returned `written-by-b-dd203981c8ce` for `rollback-b-dd203981c8ce` and direct D1 readback identified B as writer. The separate operator rehearsal verified the same A guest bytes and read its own B-written record. [Discovery receipt](discovery-release-receipt.json) · [Operator receipt](operator-release-receipt.json)
