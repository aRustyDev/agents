# Rust guest and TypeScript Worker

The TypeScript Worker owns HTTP. A Rust `cdylib` targets `wasm32-unknown-unknown` and runs as a core module in a module Worker. It should accept from 1 to 4096 bytes of UTF-8, uppercase the ASCII letters, preserve other bytes, and return the same byte count. Invalid UTF-8 and allocation failures need an observable error.

The guest is the only allocator for its linear memory. For test purposes the transform may grow memory while it runs. We can reuse the compiled module. Individual requests may pause before calling the guest, so two requests can be active in the same Worker isolate. The design should give the TypeScript and Rust implementers enough information to implement and check the same boundary. An in-process test can use the local Wrangler and workerd runtime.

Local settings are Wrangler 4.170.0, workerd 1.20261129.1, Rust 1.100.1, compatibility date 2026-12-01, and an empty compatibility flag list.
