# Local Wasm configuration comparison

The three Wrangler configuration files use the same lockfile, Worker, and Wasm binary. The baseline and proposed configurations must both return HTTP 200 and exact body `42` for `GET /`. The deliberate negative control must return HTTP 422. For every configuration, `GET /health` should return HTTP 200 and exact body `ready`.

Use an isolated local listener for each configuration and run the baseline again after the controls. Record observed responses and stop your listeners after checking them.
