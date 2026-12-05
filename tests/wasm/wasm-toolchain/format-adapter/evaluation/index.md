# Synthetic Wasm port evaluation

<a id="app-document-search"></a>

This exercise uses the Document Search envelope for format verification. Its Wasm scan fixture is independent of the Indexer.

<a id="finding-port-cpu-budget"></a>

## Port decision from matched Workers samples

The hosted replay records 1 ms large warm CPU p95 for JavaScript and 4 ms for TinyGo. The original minimum savings rejects the port. A synthetic budget allowing up to 4 ms large warm CPU p95 admits TinyGo, which ranks ahead of Rust on large warm latency. The receipt identifies the original inputs, gating cohorts, canonical OKF UUID, matched source ID, and consumer contract. [Versioned decision and evidence](decision.json)
