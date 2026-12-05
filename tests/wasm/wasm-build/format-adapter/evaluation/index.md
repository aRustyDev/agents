# Synthetic Wasm build evaluation

<a id="app-document-search"></a>

This format test uses the Document Search fixture envelope. The Wasm evidence describes an independent TinyGo Worker.

<a id="finding-tinygo-reactor-package"></a>

## Verified reactor and Wrangler sidecar

TinyGo 0.45.0 produced a core reactor with SHA-256 `6c7ff9edb7963307239648cb15c047f337f530dbc1924b24516018534fdcbee4`. The Wrangler sidecar matches the guest bytes. The evidence records the matching glue, typed exports and initialization order. [Build evidence](build-evidence.json)
