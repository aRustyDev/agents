# Synthetic Wasm tuning evaluation

<a id="app-document-search"></a>
This format test uses the Document Search application ID as a test envelope. The measured system is a standalone synthetic checksum fixture.

<a id="finding-checksum-build-gates"></a>
## Checksum build gates

The local run chose `optimized` over `raw`. The packaged core module is
90 bytes against the 92-byte
cap. The emitted JavaScript and Wasm total 768 bytes
and the median warm throughput was 212.09 requests/s. The consumer recomputed
that median and checked the exact chosen bytes against the independent oracle.

- [Versioned tuning receipt](tuning-v1.json)
- [Build consumer receipt](build-consumer.json)
