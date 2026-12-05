# Workers capability and provenance checks

Use the [Workers ABI toolchain](../worker-abi/README.md) and `wasm-tools`. From the skill root, run:

```sh
python3 tools/shared/worker_p1.py security .cache/p1-receipts --install
```

The synthetic module calls a host function from its start function. The probe supplies that function in both runs. The empty policy rejects the import before the function can run. The matching policy lets the start function run. The ABI Worker also rejects both declared-length and chunked bodies above 4,096 bytes before it instantiates its guest.

To create and check a manifest manually, dry-run the ABI Worker into a scratch directory after installing its pinned npm dependencies.

```sh
scratch=$(mktemp -d)
(cd examples/worker-abi && npm exec -- wrangler deploy --dry-run --outdir "$scratch/bundle")
python3 tools/shared/wasm_provenance.py record "$scratch/bundle" "$scratch/manifest.json"
python3 tools/shared/wasm_provenance.py verify "$scratch/bundle" "$scratch/manifest.json"
```

Keep a trusted copy of the manifest. Its checks cover the packaged JavaScript and Wasm plus the fixture's lockfiles, Rust toolchain selector, and Wrangler config. The automated test modifies the packaged Wasm and JavaScript independently, restores each, and confirms the original manifest passes again.

## Verify a signed package locally

The [signed sample](signed/manifest.json) covers the final entry JavaScript, wasm-bindgen glue, and core Wasm. This public fixture uses the [synthetic staging target](target.json), a [fixture issuer](trust/issuer.pem), and a [pinned fixture producer certificate](trust/producer.pem). Use OpenSSL 3 and run from the root of the packaged skill. In an agents checkout, use the same scripts from `packages/tools/wasm/` and pass the fixture paths from this skill.

```sh
python3 tools/shared/signed_worker.py verify assets/examples/worker-security/signed \
  --target assets/examples/worker-security/target.json --worker wasm-package-fixture-staging

scratch="$(mktemp -d)"
python3 assets/examples/worker-security/check_signed.py \
  --target assets/examples/worker-security/target.json --output "$scratch/signed-controls.json"
```

The second command checks that different module bytes, an altered manifest, and a different valid signer fail before upload transport. Use independently approved target and certificate material for an actual release.
