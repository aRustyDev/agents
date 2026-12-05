# Synthetic Wasm security evaluation

<a id="app-document-search"></a>

The local arithmetic fixture exercises the v1 format in the Document Search test envelope.

<a id="finding-wasm-package-approved"></a>

## Verify the packaged arithmetic guest

The CMS verification accepted manifest SHA-256 `cc81562bc954e7684a8013336ad23c00f09593a6d6fcfe3957a9c1858e640c4e` under the enrolled fixture producer. The consumer verified the same manifest, checked the single granted import, and received HTTP 200 with body `42`. [Approval](approval.json) · [Local integration result](integration.json)
