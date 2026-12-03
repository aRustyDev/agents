set shell := ["sh", "-eu", "-c"]
set working-directory := '..'

# Validate the Agent Skills scaffold and distilled navigation.
check validator:
    uv run --locked python '{{validator}}' .
    uv run --locked python tools/corpus.py audit

# Build and run the four local Workers.
workers:
    python3 tools/examples.py workers .cache/receipts

# Diagnose missing imports, WASI imports, and a truncated module.
diagnose:
    python3 tools/examples.py diagnose .cache/receipts

# Measure JavaScript, raw Wasm, and optimized Wasm across fresh local processes.
benchmark:
    python3 tools/examples.py benchmark .cache/receipts
