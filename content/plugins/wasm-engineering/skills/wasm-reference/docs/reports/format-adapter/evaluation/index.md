# Synthetic Wasm reference evaluation

<a id="app-document-search"></a>

This format fixture uses the Document Search envelope to exercise the handoff checker. The Wasm evidence applies to the independent TinyGo Worker example.

<a id="finding-tinygo-version"></a>

## TinyGo reactor flags are version scoped

The Worker fixture uses TinyGo 0.45.0 with -target=wasm -buildmode=c-shared. This makes a core reactor, which initializes via _initialize before its exported functions are called. The canonical OKF record is `cloudflare/tinygo-worker.md` with UUID `2d175770-cb1b-45b1-8b8a-6cdc5f72d133` and source `s2` (`src-ba706ff79462fe8d`). An unknown version requires version identification before a consumer applies the flags. [Lookup evidence](lookup-evidence.json) · [TinyGo 0.45.0 flag definition](https://github.com/tinygo-org/tinygo/blob/v0.45.0/main.go#L1895)
