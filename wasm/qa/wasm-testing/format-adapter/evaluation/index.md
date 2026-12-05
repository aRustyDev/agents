# Synthetic Wasm compatibility evaluation

<a id="app-document-search"></a>

The Document Search application ID is the format-test envelope. This exercise uses a synthetic local arithmetic Worker.

<a id="finding-wrangler-upgrade"></a>

## The tested Wrangler upgrade preserved the arithmetic result

Wrangler 4.169.0 and workerd 1.20261127.1 served HTTP 200 with body `42`. Wrangler 4.170.0 and workerd 1.20261129.1 produced the same result at compatibility date `2026-12-01` with empty explicit flags. The mismatched guest returned HTTP 422 and identified the `./index_bg.js` import namespace. Restoring the matched guest returned HTTP 200 with `42`. The version 1 matrix has SHA-256 `562758c09549fc2a06e58fcd40b21caa69569cc8d24a15712ae95f0dc0ff2547`. [Observed compatibility matrix](matrix.json)
