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

## Gate a three-module upload on dedicated staging

The [signed manifest](signed/manifest.json) covers the final JS entry, wasm-bindgen glue and Rust core module separately. It also fixes the account, Worker name, entry point, compatibility date, flags and bindings. The package uses the [Rust arithmetic example](../rust-module/README.md), rustc 1.100.1, wasm32-unknown-unknown and wasm-bindgen 0.2.130. The entry imports the generated modules from the same directory. The expected response is `42`.

The [upload gate](../../tools/signed_worker.py) uses a detached binary CMS signature with SHA-256. Its verifier takes the [issuer](trust/issuer.pem) and [producer certificate](trust/producer.pem) from the reviewer-controlled skill installation. The expected producer is the staging fixture named `wasm-engineering staging producer`. The maintainer enrolled both public certificates before signing. The two fixture signers and the issuer used temporary keys on the same machine. The evidence covers this local trust policy. The CI gate below separately authenticates the build and its inputs.

**Replay the recorded version offline.** From the skill root, extract the recorded destination into a scratch file.

```sh
scratch=$(mktemp -d)
python3 -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["target"]))' \
  reports/worker-p0/signed-staging-version.json > "$scratch/target.json"
pkg=examples/worker-security/signed
worker=wasm-rollback-35e70ade-staging
python3 tools/signed_worker.py replay "$pkg" --target "$scratch/target.json" \
  --worker "$worker" --receipt reports/worker-p0/signed-staging-version.json
```

The replay validates the original signature at the verification time recorded in the receipt. It recomputes the manifest tag and all three file digests. Live upload verification uses the current time. The recorded run used OpenSSL 3.5.10. Set `OPENSSL` to a compatible executable if needed.

**Exercise the pre-upload stops.** The controls change each module separately, modify the manifest, and replace its signature with a valid signature from a different producer under the same issuer. Each case must fail before the transport connects. The runner then restores the approved files. For the local runtime check, install the locked dependencies with `npm ci --prefix examples/rust-module`.

```sh
python3 examples/worker-security/check_signed.py --target "$scratch/target.json" \
  --local-worker --output "$scratch/controls.json"
```

**Upload with the operator's staging target.** Complete the [CI verification](#verify-the-ci-build-before-upload) first. Supply the independently approved account and Worker in `STAGING_TARGET`. The signed example is bound to its original destination. Use an account-scoped Workers credential through `CLOUDFLARE_API_TOKEN` or the pinned Wrangler authentication from `examples/rust-worker-d1`. Use a fresh receipt path.

```sh
python3 tools/signed_worker.py upload "$pkg" --target "$STAGING_TARGET" \
  --worker "$worker" --receipt "$scratch/version.json" \
  --ci-policy "$CI_POLICY" --ci-evidence "$CI_EVIDENCE" --upstream-archive "$UPSTREAM_ARCHIVE"
```

Verification constructs an immutable in-memory copy of the exact permitted files. That copy supplies the upload body. Cloudflare's version tag records `sha256:<manifest digest>`. The gate then requests the new version by UUID with `include=modules`, hashes each returned module and checks its name, type, size, digest and version settings. It compares the active deployment before and after. Completion requires the same active deployment. [Create Worker Version](https://developers.cloudflare.com/api/resources/workers/subresources/beta/subresources/workers/subresources/versions/methods/create/) · [Get Worker Version](https://developers.cloudflare.com/api/resources/workers/subresources/beta/subresources/workers/subresources/versions/methods/get/)

If upload acknowledgement or readback is interrupted, retain the receipt. Get the version UUID from the journal or locate the matching manifest tag in the staging version history. Run `readback` with that UUID, the same package, target, worker and receipt. This operation issues only reads. A mismatched tag, module, runtime setting or traffic assignment stops the check.

**Sign a new build.** Prepare a fresh directory with `modules/index.js`, `modules/arithmetic.js` and `modules/arithmetic_bg.wasm`. To reproduce the fixture, build the Rust example with its pinned build command, copy the generated JS and Wasm, and use the entry from this example. Have the release operator enroll the intended issuer and producer certificates in the trusted installation independently of the artifact handoff. The producer runs these commands using its own key.

```sh
python3 tools/signed_worker.py manifest "$new_package" --target "$STAGING_TARGET" --worker "$worker"
openssl cms -sign -binary -nosmimecap -md sha256 -outform DER \
  -in "$new_package/manifest.json" -signer "$producer_cert" -inkey "$producer_key" \
  -out "$new_package/manifest.p7s"
```

The upload operator receives the three modules, manifest and signature. The checked-in fixture contains only public certificates and signatures. [OpenSSL CMS verification](https://docs.openssl.org/3.5/man1/openssl-cms/) · [Local controls](../../reports/worker-p0/signed-package-controls.json) · [Staging readback](../../reports/worker-p0/signed-staging-version.json)


## Verify the CI build before upload

The [producer workflow](ci/wasm-worker-build.yml) rebuilds from a reviewed Git commit on a GitHub-hosted macOS arm64 runner. The build job verifies the upstream wasm-bindgen 0.2.130 release archive, fetches the 11 crate archives pinned by Cargo.lock, checks their hashes, and builds with Rust 1.100.1 for wasm32-unknown-unknown using frozen dependencies. It emits the JS entry, generated glue, Wasm and a build record. A separate GitHub-hosted job downloads that build by artifact ID and attests the record with GitHub Actions OIDC. Its signing credentials are scoped to that job. [Build script](ci/build_record.py) · [GitHub artifact attestations](https://github.com/actions/attest)

To prepare the producer in a selected repository, run the following from the skill root with `CHECKOUT` set to that checkout. Review and commit the files on the intended branch. The workflow runs when these paths change and also supports manual dispatch.

```sh
fixture="$CHECKOUT/wasm-ci-fixture"
mkdir -p "$CHECKOUT/.github/workflows" "$fixture/src"
cp examples/worker-security/ci/wasm-worker-build.yml "$CHECKOUT/.github/workflows/"
cp examples/worker-security/ci/build_record.py examples/rust-module/Cargo.toml \
  examples/rust-module/Cargo.lock examples/rust-module/rust-toolchain.toml "$fixture/"
cp examples/rust-module/src/lib.rs "$fixture/src/"
cp examples/worker-security/signed/modules/index.js "$fixture/"
```

Supply an operator-controlled JSON policy with `repository` (canonical owner/name), `ref` (full refs/heads or refs/tags name) and `revision` (reviewed 40-hex Git commit). Obtain those pins and the checked workflow from a trusted checkout. A bundle submitted with the build cannot choose its own identity or roots. The verifier pins the Actions issuer, exact workflow path at the expected ref, source and signer commits, GitHub-hosted runner, SLSA v1 predicate, and the signed subject’s name and digest. It checks the record against the installed source files, Cargo checksums, the separately authenticated upstream release, and every module in the CMS-verified upload snapshot. The upstream release attestation identifies the distributor, asset and tagged revision. The crate checks establish integrity against the reviewed lockfile. [Verifier](../../tools/ci_provenance.py) · [GitHub CLI verification](https://cli.github.com/manual/gh_attestation_verify) · [Upstream release verification](https://cli.github.com/manual/gh_release_verify-asset)

Use Python 3.11+, OpenSSL 3 and GitHub CLI with `gh release verify-asset` and `gh attestation verify` (tested with 2.106.0). Download the named run artifact and the upstream archive to scratch. Use a policy from the release operator and the staging target used by the signed package. The preflight can read GitHub for release verification. The upload command uses the same checks before accessing Cloudflare credentials.

```sh
gh run download "$RUN_ID" --repo "$PRODUCER_REPO" --name "wasm-worker-provenance-$ATTEMPT" --dir "$CI_EVIDENCE"
asset=wasm-bindgen-0.2.130-aarch64-apple-darwin.tar.gz
gh release download 0.2.130 -R wasm-bindgen/wasm-bindgen -p "$asset" -D "$scratch"
UPSTREAM_ARCHIVE="$scratch/$asset"
python3 tools/signed_worker.py verify-ci examples/worker-security/signed \
  --target "$STAGING_TARGET" --worker "$worker" --ci-policy "$CI_POLICY" \
  --ci-evidence "$CI_EVIDENCE" --upstream-archive "$UPSTREAM_ARCHIVE"
```

The [wrong-builder control](check_ci_controls.py) first verifies a published CLI build under its actual workflow. It holds the bytes, bundle, issuer, runner, repo, ref and revision fixed while requiring the Worker build workflow. It also tries substituted and missing upstream bytes and missing CI evidence. Each trial must reject before contacting Cloudflare or allocating an upload journal.

```sh
gh release download v2.106.0 -R cli/cli -p gh_2.106.0_linux_amd64.tar.gz -D "$scratch"
(cd "$scratch" && gh attestation download gh_2.106.0_linux_amd64.tar.gz -R cli/cli)
gh attestation trusted-root > "$scratch/trusted-root.jsonl"
python3 examples/worker-security/check_ci_controls.py \
  --binary "$scratch/gh_2.106.0_linux_amd64.tar.gz" \
  --bundle "$scratch/sha256:a476449fa9625413c54a3734eded62e9e480e49f421ff08e7f3b3879c059a033.jsonl" \
  --trusted-root "$scratch/trusted-root.jsonl" --archive "$UPSTREAM_ARCHIVE"
```
