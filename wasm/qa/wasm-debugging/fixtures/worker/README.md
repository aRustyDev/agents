Both commands use `unit.wasm` in this directory. The harness uses Node.js 26.14.0. The Worker test uses workerd 1.20261129.1, compatibility date 2026-12-01, with no explicit flags.

```sh
node harness.mjs
workerd test worker.capnp
```
