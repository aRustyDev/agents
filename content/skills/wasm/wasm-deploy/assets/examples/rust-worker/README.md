# Run a complete Rust Worker

The `worker` crate exports the Rust fetch handler through generated JavaScript and Wasm. The Wrangler entrypoint is `build/index.js`, which `worker-build` generates alongside `build/index_bg.wasm`.

## Build and run

Use Rust 1.100.1 with `wasm32-unknown-unknown`, Node.js, npm, `worker-build` 0.9.0, and `wasm-bindgen-cli` 0.2.130. `rust-toolchain.toml` selects Rust and the target when you use Rustup-managed commands.

```sh
cargo install --locked worker-build --version 0.9.0
cargo install --locked wasm-bindgen-cli --version 0.2.130
export WASM_BINDGEN_BIN="$(command -v wasm-bindgen)"
npm ci
npm run build
npm run dev -- --ip 127.0.0.1 --port 8787
```

The build runs `worker-build --release --no-opt . --locked`. It forwards `--locked` to Cargo. The fixture skips the optional Binaryen step so the result isolates compile, glue generation, and bundling. Run the HTTP check from another terminal.

```sh
test "$(curl -fsS http://127.0.0.1:8787/)" = 42
```

## Reproduce a missing entrypoint

From the fixture directory, create a disposable Wrangler config with the same `main` but without its custom build hook. The config directory has no generated `build/index.js`.

```sh
scratch=$(mktemp -d)
node --input-type=module -e '
  import { readFileSync, writeFileSync } from "node:fs";
  const { build, ...config } = JSON.parse(readFileSync("wrangler.jsonc", "utf8"));
  writeFileSync(process.argv[1], JSON.stringify(config));
' "$scratch/wrangler.json"
npm exec -- wrangler deploy --dry-run --config "$scratch/wrangler.json" --outdir "$scratch/dist"
```

Wrangler exits `1` and reports that the entry-point file at `build/index.js` was not found. Run `npm run build` in the fixture and then use the original config. A successful dry run yields `dist/index.js` and a matching Wasm module.

```sh
npm run build
test -f build/index.js && test -f build/index_bg.wasm
npm exec -- wrangler deploy --dry-run --outdir dist
```

## Observed result

On macOS arm64, three requests returned status `200` and body `42` after restoring the original config. The run used Rust and Cargo 1.100.1, `worker` and `worker-build` 0.9.0, `wasm-bindgen` 0.2.130, Node 26.14.0, npm 11.21.3, Wrangler 4.170.0, workerd package 1.20261129.1, and compatibility date `2026-12-01`. See [the receipt](receipt.json) for the generated Wasm import and export inventory.
