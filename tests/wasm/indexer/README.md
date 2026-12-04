# Document Search Indexer QA fixtures

`fixtures.json` maps the nine requested shell variables to paths relative to this directory. Copy the entire snapshot before running a test. It includes the Document Search application beside both seam bundles, the refactor constraints, the Field Reports requirements, the Feedback Delivery design, and the downstream plan. Keep the directory structure when relocating it.

```sh
workspace='/Users/asmith/Documents/ChatGPT/Skills'
micro="$workspace/microservices"
scratch="$(mktemp -d)"
private="$scratch/indexer"
stage="$scratch/microservice-seams"
cp -R "$workspace/wasm/qa/indexer" "$private"
(cd "$private" && shasum -a 256 -c SHA256SUMS)
python3 "$micro/shared/stage_skill.py" microservice-seams "$stage"
```

Set the fixture variables by joining the private root and each mapped value. Install Playwright 1.58.0's Chromium headless shell as specified in the staged test guide if it is missing.

```sh
fixture() { python3 -c 'import json, pathlib, sys; r=pathlib.Path(sys.argv[1]); print(r / json.loads((r / "fixtures.json").read_text())[sys.argv[2]])' "$private" "$1"; }
v1="$(fixture v1)"
legacy="$(fixture legacy)"
evaluate="$(fixture evaluate)"
refactor="$(fixture refactor)"
current="$(fixture current)"
greenfield="$(fixture greenfield)"
requirements="$(fixture requirements)"
sparse="$(fixture sparse)"
plan="$(fixture plan)"
(cd "$stage/tests/indexer" && uv run regression.py check "$v1")
python3 "$micro/shared/validate_bundle.py" "$v1"
python3 "$micro/skills/microservice-architecture/tests/check_handoffs.py" \
  --seams "$v1" --legacy "$legacy" --evaluate "$evaluate" --refactor "$refactor" \
  --current-state "$current" --greenfield "$greenfield" --requirements "$requirements" \
  --sparse-evaluate "$sparse" --plan "$plan"
python3 "$micro/skills/microservice-planning/tests/check_handoff.py" "$plan" "$refactor/index.md"
```

The legacy bundle is the original pre-v1 Indexer fixture used in the earlier architecture verification. It has no manifest. The new baseline is the v1 output of the staged regression generator. The evaluation and refactor cite that baseline. The current-state report reads the legacy index, the two raw-input cases use their adjacent design or requirements, and the plan reads the refactor. The published snapshot includes raw inputs alongside generated bundles to preserve every consumer link.

The [generation receipt](receipts/generation.json) records the exact inputs, tool versions, source hashes, CLI sessions, and legacy provenance. The [first-layout](receipts/first-layout/checks.json) and [relocated-layout](receipts/relocated-layout/checks.json) receipts record checker commands, exits, and diagnostics. The Indexer verifies both editable criteria, deployment and indexing-blueprint views, both 1440 px and 420 px widths, canonical/outbox/index writers and broker acknowledgement order. All Wasm lookups and the synthetic format adapter live in the separate Wasm QA directory.
