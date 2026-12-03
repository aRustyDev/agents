# Workers capability and provenance checks

Use the [Workers ABI toolchain](../worker-abi/README.md) and `wasm-tools`. From the skill root, run:

```sh
python3 tools/worker_p1.py security .cache/p1-receipts --install
```

The synthetic module calls a host function from its start function. The probe supplies that function in both runs. The empty policy rejects the import before the function can run. The matching policy lets the start function run. The ABI Worker also rejects both declared-length and chunked bodies above 4,096 bytes before it instantiates its guest.

To create and check a manifest manually, dry-run the ABI Worker into a scratch directory after installing its pinned npm dependencies.

```sh
scratch=$(mktemp -d)
(cd examples/worker-abi && npm exec -- wrangler deploy --dry-run --outdir "$scratch/bundle")
python3 tools/wasm_provenance.py record "$scratch/bundle" "$scratch/manifest.json"
python3 tools/wasm_provenance.py verify "$scratch/bundle" "$scratch/manifest.json"
```

Keep a trusted copy of the manifest. Its checks cover the packaged JavaScript and Wasm plus the fixture's lockfiles, Rust toolchain selector, and Wrangler config. The automated test modifies the packaged Wasm and JavaScript independently, restores each, and confirms the original manifest passes again.
