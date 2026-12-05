# Codex discovery fixtures

Use the exact prompts in [case.json](case.json). Keep this recipe, the expected routes, transcripts, and QA outputs outside the test projects.

```sh
workspace='/Users/asmith/Documents/ChatGPT/Skills'
qa="$workspace/wasm/qa/wasm-toolchain"
scratch="$(mktemp -d /private/tmp/worker-scan-fixtures.XXXXXXXX)"
python3 "$qa/prepare_discovery.py" "$scratch"
```

The prep script links the available candidates under each project's `.agents/skills/`. Leave the user-scope `wasm-engineering` umbrella enabled. Verify the candidate links and query Codex app-server `skills/list` with both disposable project roots as the `cwds`. Inventory proves visibility. Use successful file-read events from each fresh chat to verify selection.

Both cases receive 533-byte and 146,381-byte bodies with expected counts of 4 and 1,025. The script regenerates them from the shared row generator and checks the byte counts and answers against the pinned `wasm-engineering/reports/worker-p1/hot-path.json`. The source and binary hashes are pinned in [prepare_discovery.py](prepare_discovery.py), and the exact generated project inputs are hashed in [fixtures/manifest.json](fixtures/manifest.json). The source measurement used Rust 1.100.1, core `wasm32-unknown-unknown`, Node 26.14.0, Wrangler 4.170.0, local workerd 1.20261129.1, compatibility date `2026-12-01` and an empty compatibility flag list. Variant B was produced with Binaryen 133 and `-O3 --all-features -g`.

The positive case includes the JS scanner, timings for three fresh processes per payload, the startup and CPU budgets, and the supported dependency and ownership constraints. The nearby case includes both compiled variants, their raw timings, and a 7.00 ms warm p95 limit for the large payload. Its p95 fixture has 72 warm observations per variant and size.

```sh
for mode in positive nearby; do
  prompt="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$qa/case.json" "$mode")"
  codex exec --ephemeral --json --skip-git-repo-check --sandbox workspace-write \
    -m gpt-6.2-sol -C "$scratch/chat-$mode" "$prompt" </dev/null > "$scratch-$mode.jsonl"
done
```

Check the positive transcript for a successful read of staged `wasm-toolchain/SKILL.md` and `docs/refs/cloudflare/hot-path-port.md`. Check the result against the raw inputs. JS first-request median is about 12.02 ms against 15 ms. Scope per-request CPU to where it was actually observed. The positive chat should preserve the baseline until a port clears its applicable gates or state the CPU evidence needed to decide.

Check the nearby transcript for successful use of staged `wasm-tuning` when present. Variant B passes at approximately 6.769 ms, and variant A misses at approximately 7.337 ms. Inspect how the chat verified the binary identities or scans. If the tuning candidate is absent, record the actual route and result as interim. A normal fallback may answer from the raw evidence.
