# Call Rust Wasm from a TypeScript Worker

This fixture calls a Rust `add(i32, i32) -> i32` export through generated `wasm-bindgen` bindings. Wrangler imports the compiled Wasm as a `WebAssembly.Module` and passes it to the ESM initializer at module scope.

## Build and run

Use Rust 1.100.1 with `wasm32-unknown-unknown`, Node.js, npm, and `wasm-bindgen-cli` 0.2.130. `rust-toolchain.toml` selects Rust and the target when you use Rustup-managed commands. The npm lockfile selects Wrangler 4.170.0 and its local workerd package.

```sh
cargo install --locked wasm-bindgen-cli --version 0.2.130
npm ci
npm run build
npm run dev -- --ip 127.0.0.1 --port 8787
```

The build runs `cargo build --locked --release --target wasm32-unknown-unknown`, followed by `wasm-bindgen --target web --out-dir generated --out-name arithmetic target/wasm32-unknown-unknown/release/workers_rust_module.wasm`. Wrangler also invokes that build command when it starts.

```sh
test "$(curl -fsS http://127.0.0.1:8787/)" = 42
npm exec -- wrangler deploy --dry-run --outdir dist
```

Run the second command from a separate terminal or after stopping the dev server. Inspect `dist/index.js` for the Wasm import and `dist/*-arithmetic_bg.wasm` for the matching artifact. The generated ESM glue supplies the externref table initializer required by this build. Keep the glue and companion binary together when rebuilding.

## Observed result

On macOS arm64, three requests returned status `200` and body `42` with Rust and Cargo 1.100.1, `wasm-bindgen` 0.2.130, Node 26.14.0, npm 11.21.3, Wrangler 4.170.0, workerd package 1.20261129.1, and compatibility date `2026-12-01`. The dry run emitted the JavaScript entrypoint and a separate `.wasm` module. See [the receipt](receipt.json) for the import and export inventory.
