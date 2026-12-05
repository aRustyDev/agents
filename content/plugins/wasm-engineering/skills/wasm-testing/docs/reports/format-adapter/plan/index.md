# Synthetic Wasm compatibility consumer plan

<a id="app-document-search"></a>

<a id="task-replay-wrangler-upgrade"></a>

## Recheck the proposed runtime

Use the command and artifact digests in the [Wrangler upgrade finding](../evaluation/index.md#finding-wrangler-upgrade) to replay both the expected failure and the restored positive.

<a id="task-check-indexer-record"></a>

## Resolve the Document Search service

Follow the [Indexer service record](../../../../../../../../tests/wasm/indexer/v1/bundle/index.md#svc-indexer) to test stable upstream record resolution in the same plan. The arithmetic Worker is a synthetic exercise independent of the Indexer implementation.

<a id="task-use-frozen-wasm-testing-family"></a>

## Verify the frozen family before replay

Use the [final wasm-testing baseline finding](../evaluation/index.md#finding-frozen-wasm-testing-family) to verify the skill hashes before replaying the original discovery cases and controls. The [Wrangler upgrade finding](../evaluation/index.md#finding-wrangler-upgrade) supplies the compatibility receipt and replay commands.

<a id="task-replay-unexpected-matrix-handoff"></a>

## Replay the unexpected failure

Use the [unexpected matrix handoff finding](../evaluation/index.md#finding-unexpected-matrix-handoff) to reproduce the failing row and its closest passing control. Check the original request again after applying the configuration repair in a copy.
