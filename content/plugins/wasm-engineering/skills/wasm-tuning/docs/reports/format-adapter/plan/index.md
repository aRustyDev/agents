# Synthetic Wasm handoff plan

<a id="app-document-search"></a>
This format test uses the Document Search application ID as a test envelope.

<a id="task-verify-checksum-build"></a>
## Verify the synthetic checksum build

Carry the chosen SHA-256 and verified workload to the build step.
[Checksum build gates](../evaluation/index.md#finding-checksum-build-gates)

<a id="task-resolve-indexer-source"></a>
## Resolve the independent Indexer source

Confirm that the separate upstream service record can be resolved through its
stable ID. [Indexer service record](../../../../../../../../tests/wasm/indexer/v1/bundle/index.md#svc-indexer)
