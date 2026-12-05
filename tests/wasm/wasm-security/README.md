# wasm-security QA

[wasm-security](../../../content/skills/wasm-security/SKILL.md) leads artifact acceptance to the [Workers capability and provenance guide](../../../content/skills/wasm-engineering/docs/refs/cloudflare/guest-capabilities.md) and host policy decisions to [host boundaries](../../../content/skills/wasm-engineering/docs/refs/wasm/design/host-boundaries.md). Skill Creator passed on the candidate and the two staged entries. The staged guide, example and verifier paths resolved to the original workspace files. OpenLore resolved 270 concepts and 69 concept pairs under the canonical OKF v0.3 root. QMD 2.9.0 indexed 276 Markdown files from that same root and retrieved the capability guide as `#a2f102`. [Skill validation](receipts/skill-validation.log) · [OpenLore result](receipts/openlore-graph-stats.json) · [QMD result](receipts/qmd.log)

## Local package and host controls

| Check | Exit | Observation |
| --- | ---: | --- |
| CMS manifest and packaged arithmetic | 0 | The enrolled issuer and producer authenticated manifest `cc81562bc954e7684a8013336ad23c00f09593a6d6fcfe3957a9c1858e640c4e`. Entry JS, glue and Wasm matched. Local Wrangler and workerd returned HTTP 200 with body `42`. |
| Signature and module controls | 0 | The gate rejected changes to each module and the manifest. A valid signature by the alternate producer under the same issuer failed signer verification. The failure paths made zero upload transport connections. The original then verified again. |
| Import and body policy | 0 | The empty allowlist denied `fixture.unexpected` with HTTP 403 before the synthetic start callback ran. The matching allowlist ran the callback. Bodies of 4,097 bytes with declared length and with chunked transfer each returned HTTP 413 before guest start. A subsequent six-byte request returned HTTP 200 and `VERIFY`. |
| ABI package byte controls | 0 | The trusted digest baseline detected differences in the bundled ABI loader and Wasm independently. |

The arithmetic runtime's only granted function was `./arithmetic_bg.js::__wbindgen_init_externref_table`, with no Worker bindings. The separate ABI Worker's 4,096-byte limit is application code. The evidence covers local workerd 1.20261129.1 on macOS arm64 with compatibility date `2026-12-01` and no flags, Wrangler 4.170.0, Node 26.14.0, OpenSSL 3.5.10 and core Wasm targeting `wasm32-unknown-unknown`. The existing arithmetic package records rustc 1.100.1 and wasm-bindgen 0.2.130. The ABI fixture was rebuilt with rustc 1.100.1 and its matching wasm32 standard library after the initial compiler lacked the target. [Signed checks](receipts/signed-controls.json) · [Boundary checks](receipts/boundary.json) · [Build and rerun](receipts/boundary.log) · [Initial diagnostic](receipts/boundary-initial.log)

### Reproduce the local checks

Run from this QA directory. Use the installed fixture content pinned in [inputs.sha256](receipts/inputs.sha256). Copy the inputs before running tools that write output. Install the lockfile dependencies into that copy using npm 11.21.3 and provide rustc 1.100.1 with its `wasm32-unknown-unknown` target and wasm-tools 1.264.0 on the path.

```sh
qa="$PWD"
scratch=$(mktemp -d)
installed=/Users/asmith/.agents/skills/wasm-engineering
(cd "$installed" && shasum -a 256 -c "$qa/receipts/inputs.sha256")
mkdir -p "$scratch/source/examples" "$scratch/source/reports/worker-p0"
cp -R "$installed/tools" "$scratch/source/"
cp -R "$installed/examples/worker-security" "$installed/examples/rust-module" \
  "$installed/examples/worker-abi" "$scratch/source/examples/"
cp "$installed/reports/worker-p0/signed-staging-version.json" "$scratch/source/reports/worker-p0/"
export PYTHONDONTWRITEBYTECODE=1 XDG_CONFIG_HOME="$scratch/config"
export npm_config_cache="$scratch/npm-cache"
export OPENSSL=/opt/homebrew/opt/openssl@3.5/bin/openssl
export WRANGLER_LOG_PATH="$scratch/wrangler.log"
(
  cd "$scratch/source"
  npm ci --prefix examples/rust-module
  npm ci --prefix examples/worker-abi
  python3 -c 'import json; print(json.dumps(json.load(open("reports/worker-p0/signed-staging-version.json"))["target"]))' > "$scratch/target.json"
  python3 examples/worker-security/check_signed.py --target "$scratch/target.json" \
    --local-worker --output "$scratch/signed-controls.json"
  python3 tools/worker_p1.py security "$scratch/boundary"
)
```

In this session the scratch copies used the workspace's already installed lockfile dependencies. The fresh boundary build used the staged Rust 1.100.1 compiler and wasm32 sysroot with `CARGO_TARGET_WASM32_UNKNOWN_UNKNOWN_RUSTFLAGS` as recorded in the session logs.

## Native Wasm handoff

The approval carries the decision, issuer and signer fingerprints, three-module manifest inventory, import policy, runtime settings and canonical guide UUID. The integration consumer reverified the scratch package, compared the approval to the verified bytes and local settings, and issued a local service-binding request. It returned HTTP 200 with body `42`. Replacing the glue with the comment-appended copy caused exit 1 at the signed inventory comparison, before workerd execution. [Approval](receipts/approval.json) · [Integration result](receipts/integration.json) · [Approved invocation](receipts/consume.log) · [Substitution invocation](receipts/substituted.log)

```sh
python3 prepare_discovery.py "$scratch/source" "$scratch/chats"
workerd="$scratch/source/examples/rust-module/node_modules/workerd/bin/workerd"
python3 handoff.py approve "$scratch/source" "$scratch/chats/positive/received" \
  "$scratch/approval.json" --workerd "$workerd"
python3 handoff.py consume "$scratch/source" "$scratch/chats/positive/received" \
  "$scratch/approval.json" --workerd "$workerd"
python3 handoff.py consume "$scratch/source" "$scratch/chats/positive/changed" \
  "$scratch/approval.json" --workerd "$workerd"
```

The commands above expect exits 0, 0 and 1 for approval and the two consumer calls. The locally enrolled certificates support the fixture signer decision. The scope of the fresh run is local package identity, import policy and request-body enforcement. Hosted CI acceptance, a new Cloudflare deployment, and runtime CPU and memory stopping conditions remain outside the observed evidence.

## Published Indexer regression

Reused the [wasm-reference publication](../wasm-reference/README.md) from [the shared Indexer snapshot](../indexer/README.md) at commit `929d4dd61a2fa7e9dd2526b3ef429e779cf20553`. A private copy matched the pinned `SHA256SUMS` digest `5bc39a69f6adaedc9749f9d6db9f7554a60fad4b7eae081017ef5a73030036a9` and every one of its 50 file entries. [Publication](https://github.com/aRustyDev/agents/tree/929d4dd61a2fa7e9dd2526b3ef429e779cf20553/tests/wasm/indexer) · [Manifest digest](receipts/indexer/manifest-sha.log) · [File checks](receipts/indexer/files-sha.log)

The harness from [the staged guide](receipts/indexer/staged-guide.log) ran the original `uv run regression.py check "$v1"` with Playwright 1.58.0 and Chromium headless shell 145.0.7632.6. Exit 0 covered the Healthy and Ready edits independently, both 1440 px and 420 px widths, write ownership and post-write broker acknowledgement, and byte-identical second builds. The initial cache lock attempt exited 2. The offline scratch-cache retry reached Chromium and failed to register its macOS Mach port. The same original checks passed with Chromium running outside the parent sandbox. [Passed regression](receipts/indexer/indexer-regression-chromium.log) · [Attempt exits](receipts/indexer/status.tsv)

## Indexer architecture and planning handoffs

| Original check | Exit | Observation |
| --- | ---: | --- |
| V1 manifest | 0 | The native Indexer bundle validated. [Command and output](receipts/indexer/indexer-manifest.log) |
| Architecture fixtures | 0 | All nine paths from the verified fixture map resolved through the original architecture checker. [Command and output](receipts/indexer/architecture-handoff.log) |
| Planning from refactor | 0 | The plan resolved 29 cited tasks, 12 cited gates and 81 local links. [Command and output](receipts/indexer/planning-handoff.log) |

## Synthetic two-source handoff

The [evaluation](format-adapter/evaluation/index.md) includes both native Wasm receipts as manifest artifacts. The [consumer plan](format-adapter/plan/index.md) cites the evaluation finding and the original Indexer's `svc-indexer` record in separate tasks under the `app-document-search` fixture envelope. Both v1 manifests and the two-source planning checker passed with exit 0. In a fresh scratch copy, renaming the finding's anchor returned exit 1 with the unresolved anchor diagnostic. [Commands and exits](receipts/adapter/status.tsv) · [Passing handoff](receipts/adapter/handoff.log) · [Broken-anchor control](receipts/adapter/broken-anchor.log)

```sh
python3 make_adapter.py "$v1" /path/to/native-receipts "$scratch/format-adapter"
```

## Fresh Codex selection

Both prompts, staging instructions and scoring criteria are recorded in the [discovery fixture recipe](discovery-fixtures.md). The [visible skills](receipts/visible-skills.json) receipt records the staged candidates and the installed umbrella skill.

| Case | Execution | Observed route |
| --- | --- | --- |
| Incoming package | Pass | Codex read `wasm-security/SKILL.md` and the canonical guest capability guide. It verified the CMS signature with the receiver's certificates, inspected the single approved import and rejected the changed glue before workerd startup. [Positive transcript evidence](receipts/discovery-positive.json) |
| Approved local call | Pass | Codex opened only `wasm-integration/SKILL.md` and returned HTTP 200 with body `42` through the local workerd service binding. The sibling skills and installed umbrella were enabled. [Nearby transcript evidence](receipts/discovery-nearby.json) |

The security discovery description now reserves selection for a new trust or policy decision or a test of rejection. Execution under established approval and grants routes to integration. Both prompts were rerun verbatim with the original fixture hashes.

## Source integrity

The [integrity receipt](receipts/source-integrity.json) compares SHA-256 fingerprints for the installed extraction source and the canonical corpus before and after the session. The [corpus note](corpus-notes.md) records the guide IDs, scope of the local evidence, and the maintainer decision.

The repository includes a [public signed replay fixture](../../../content/skills/wasm-engineering/examples/worker-security/README.md#verify-a-signed-package-locally). Its synthetic target and fixture certificates are separate from the original signed inputs above. The [public control receipt](receipts/public-signed-replay.json) records a successful verification and all five rejections.
