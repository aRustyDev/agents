# Synthetic Wasm artifact evaluation

<a id="app-document-search"></a>

This synthetic exercise uses the Document Search envelope to check the v1 handoff format. Its Wasm fixture is an independent Node.js module.

<a id="finding-compatible-replacement"></a>

## The loader accepts a compatible replacement

Stripping the optional `name` section preserved the core contract, including the required `contract.fixture` payload. The loader returned 42 for input 40 through `answer` on both binaries and rejected the structurally valid control with a renamed export. The accepted replacement digest is `10483e05de963d7507f7eca3b1e34f8b8a00079a1b1733672d26a4df6d2de139`. [Artifact inventory](inventory.json) · [Versioned loader receipt](handoff.json)
