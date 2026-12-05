# Maintain the corpus and the skill

`docs/refs/` is the editable corpus. OpenLore serves it in a single docset. QMD indexes the same files and can generate a temporary view of the refined subset. Captured source cards, refined synthesis, and distilled workflows use `x-wasm-stage` to record their place in the same corpus.

## Refresh and review

Run `just corpus::refresh` to retrieve the seed inventory and recorded discoveries. Python 3 and curl are required. The candidate manifest and review delta go to `.cache/`. The acquisition limit is one request per seed or named discovery, a bounded redirect chain, and a 3 MB response cap. Use findings from the coverage matrix to add new sources to `discovered.json`. Preserve failed attempts, redirects, canonical duplicates, and superseded resources in the reviewed manifest.

Inspect the candidate and delta before applying a refresh. Use `uv run --locked python tools/capture.py CANDIDATE` to update the reviewed manifest and capture cards. Pass a candidate only after reviewing reuse and provenance. Review stale cards explicitly if a previously accessible source disappears. Use `just corpus::backlinks` after changing Markdown links and `just corpus::check` to regenerate the verification reports. The capture tool preserves existing document UUIDs.

## Verify the corpus and skill

- **OKF** Run `just corpus::validator` to fetch and verify the pinned validator. `OKF_VALIDATOR` can point to an existing copy.
- **Graph** Run `just corpus::pilot` and `just corpus::check`. The sibling lore_okf source and environment must match the fingerprint. `reports/body-backlinks.json` records absolute occurrences for the final Markdown. Stored `x-wasm-backlinks` lines are body-relative.
- **OpenLore** Run `just corpus::serving` with OpenLore 0.8.0 and OpenSSH. The probe uses temporary keys and confirms the reader's designated scope. To configure a persistent local instance, enroll the intended reader identity with the `wasm-reader` role and run `openlore -config openlore.yml .`.
- **QMD** Use QMD 2.9.0 and download the [pinned GGUF model](https://huggingface.co/ggml-org/embeddinggemma-300M-GGUF/resolve/0f741b5a6585bd53aeb15cd1372c56f2a0f65e12/embeddinggemma-300M-Q8_0.gguf) to a local path. Run `just corpus::retrieval MODEL`. The probe checks the model hash and discards the indexes at exit.
- **Skill** Run `just skill::check /path/to/skill-creator/scripts/quick_validate.py`. Run `npm ci` in the example directories and install the pinned toolchains before `just skill::workers`. Run `just skill::workers-p0` for the ABI, compatibility, and D1 scenarios. Run `just skill::workers-p1` for the local release rehearsal, guest capability and provenance checks, and profiled hot-path port. The P1 runner accepts `--install` and writes the baseline CPU profile beside its receipts. The P0 runner also accepts `--install` when invoked directly with `python3 tools/worker_scenarios.py all .cache/p0-receipts --install`. `just skill::diagnose` accepts `WASM_TOOLS`, and `just skill::benchmark` also accepts `WASM_OPT`. All runtime checks require local loopback access.

Run `just skill::first-request-check` to replay the matched first requests, porting gates and recovery evidence offline. Use `just skill::small-warm-check` to replay the separate 533-byte client, proxy and Worker timing study. The [hosted benchmark runbook](../examples/worker-hot-path/README.md) includes the local no-op control, the dedicated staging procedure and interrupted-run recovery.

## Review handoff

Run `just skill::secondary-hosts` after installing the tool versions in the [secondary host suite](../examples/secondary-hosts/README.md). For an assessment update, follow the [workflow review procedure](../tests/README.md) and verify the new evidence against the flow criteria.

The skill maintainer owns the source manifest, corpus contract, and published skill. Assign separate authors and reviewers for Workers integration, Rust tooling, secondary hosts and ABI, and verification tooling. The reviewer checks the applicable host and target, exact toolchain or documentation revision, source attribution, and any test assertion. Record `verified` with the actual actor and time only after the check succeeds. Update `generated.at` after a meaningful body edit, preserve UUIDs through moves, and check inbound navigation after changing paths.

Run `just skill::mixed-rollout-check` to verify the saved 50/50 Rust/D1 observations, restored writer markers and isolated compatibility comparison offline. The [release runbook](../examples/worker-release/README.md) gives the local schema control, hosted command and interrupted-run recovery.
