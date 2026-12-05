# Synthetic Wasm integration evaluation

<a id="app-document-search"></a>

This evaluation uses the Document Search envelope to test the handoff format. The TinyGo Worker is an independent synthetic exercise.

<a id="finding-tinygo-worker-call"></a>

## TinyGo reactor call verified over local HTTP

The bundled core Wasm matched the producer SHA-256 `b765d76d6d456a66f9220516ccd52da36a3238c1ad62a6c5e82aff7ca54ff940`. The local Worker returned HTTP 200 with `42` on `GET /` for `19 + 23` and `43` for `GET /?right=24`. Each request creates a fresh Go runtime and guest instance. [Native v1 host receipt](host-evidence.json)
