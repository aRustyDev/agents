#!/bin/sh
# Run the unmodified harness against a private, verified snapshot.
set -eu
workspace=$1
indexer=$2
stage=$3
receipts=$4
micro="$workspace/content/skills/microservice"
fixture() {
  python3 -c 'import json, pathlib, sys; root=pathlib.Path(sys.argv[1]); print((root / json.loads((root / "fixtures.json").read_text())[sys.argv[2]]).resolve(strict=True))' "$indexer" "$1"
}
v1=$(fixture v1)
legacy=$(fixture legacy)
evaluate=$(fixture evaluate)
refactor=$(fixture refactor)
current=$(fixture current)
greenfield=$(fixture greenfield)
requirements=$(fixture requirements)
sparse=$(fixture sparse)
plan=$(fixture plan)

mkdir -p "$receipts"
failed=0
run() {
  name=$1
  cwd=$2
  shift 2
  status=0
  (cd "$cwd" && set -x && "$@") > "$receipts/$name.log" 2>&1 || status=$?
  printf '%s\t%s\n' "$name" "$status"
  if [ "$status" -ne 0 ]; then failed=1; fi
}

run indexer-regression "$stage/tests/indexer" uv run regression.py check "$v1"
run indexer-manifest "$workspace" python3 "$micro/microservice-decomposition/scripts/validate_bundle.py" "$v1"
run architecture-handoff "$workspace" python3 "$micro/microservice-architecture/tests/check_handoffs.py" \
  --seams "$v1" --legacy "$legacy" --evaluate "$evaluate" --refactor "$refactor" \
  --current-state "$current" --greenfield "$greenfield" --requirements "$requirements" \
  --sparse-evaluate "$sparse" --plan "$plan"
run planning-handoff "$workspace" python3 "$micro/microservice-planning/tests/check_handoff.py" "$plan" "$refactor/index.md"
exit "$failed"
