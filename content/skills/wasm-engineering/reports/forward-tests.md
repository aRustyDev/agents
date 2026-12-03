# Independent forward tests

A reviewer who authored secondary references ran fresh Workers in temporary directories. The test checked prompt-based routing using the skill description and instructions.

| Prompt | Route and evidence |
| --- | --- |
| I need to call a TinyGo WebAssembly export from a TypeScript Cloudflare Worker. Confirm that repeated requests return the expected sum under local Wrangler. | Read the skill and the TinyGo guide, then the TinyGo example README, build script, Go source, Worker source, and runtime configuration. Rebuilt using TinyGo 0.45.0 and Binaryen 133 with the compiler's glue. The reactor exposed `_initialize` and `add` and imported the fixture's expected shim functions. Three sequential and four concurrent requests returned HTTP 200 and the exact body `42`. |
| Add a JSON health endpoint to a JavaScript-only Cloudflare Worker that uses no Wasm. | Followed the regular Wrangler workflow. In a temporary JavaScript-only Worker, `/health` initially returned 404. After adding the endpoint, it returned 200 with `application/json` and body `{"status":"ok"}`. The root returned 200 with `hello`, and an unrecognized route returned 404. |

Both used Node.js 26.14.0, Wrangler 4.170.0, local workerd 1.20261129.1, and compatibility date 2026-12-01. The reviewer compared fixture hashes before and after. A separate Rust fixture-author retest followed the Rust module route and returned 200 with `42` three times from a fresh local workerd process.
