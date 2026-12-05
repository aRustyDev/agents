set shell := ["sh", "-eu", "-c"]
set working-directory := '..'

# Validate, regenerate deterministic reports, and check skill navigation.
check:
    uv run --locked python tools/official_okf.py
    uv run --locked python tools/corpus.py check

# Fetch the pinned official OKF validator and validate the reference bundle.
validator:
    uv run --locked python tools/official_okf.py --fetch

# Write a candidate acquisition manifest and review delta.
refresh candidate='.cache/source-candidate.json':
    python3 tools/sources.py refresh '{{candidate}}'
    python3 tools/sources.py review '{{candidate}}' .cache/source-delta.json

# Compare a candidate with the reviewed baseline.
review candidate:
    python3 tools/sources.py review '{{candidate}}' .cache/source-delta.json

# Regenerate Markdown metadata and body backlink locations.
backlinks:
    uv run --locked python tools/corpus.py metadata
    uv run --locked python tools/corpus.py backlinks

# Run local analytics on the canonical corpus.
graph:
    uv run --locked python tools/corpus.py graph

# Exercise occurrence, orphan, and validation checks on the pilot.
pilot:
    uv run --locked python tools/corpus.py pilot
    uv run --locked python tools/official_okf.py --pilot
    uv run --locked python -m unittest discover -s tests -v

# Prove OpenLore's local read scope.
serving:
    python3 tools/serving.py reports/pilot-serving.json --pilot
    python3 tools/serving.py reports/serving.json

# Index the pilot and canonical files and record retrieval evidence.
retrieval model:
    uv run --locked python tools/retrieval.py '{{model}}' reports/pilot-qmd.json --pilot
    uv run --locked python tools/retrieval.py '{{model}}' reports/qmd.json
