set shell := ["sh", "-eu", "-c"]
set working-directory := '..'

# Validate the Agent Skills scaffold and distilled navigation.
check validator:
    uv run --locked python '{{validator}}' .
    uv run --locked python tools/corpus.py audit

# Build and run the four local Workers.
workers:
    python3 tools/examples.py workers .cache/receipts

# Verify the ABI, compatibility matrix, and D1 persistence on local workerd.
workers-p0:
    python3 tools/worker_scenarios.py all .cache/p0-receipts

# Rehearse a release, check guest policy and provenance, and profile a hot path.
workers-p1:
    python3 tools/worker_p1.py all .cache/p1-receipts

# Smoke-test Chromium, Bun, Wasmtime Preview 1, and WIT composition in Wasmtime and Node.
secondary-hosts:
    python3 tools/secondary_hosts.py all .cache/secondary-host-receipts

# Diagnose missing imports, WASI imports, and a truncated module.
diagnose:
    python3 tools/examples.py diagnose .cache/receipts

# Measure JavaScript, raw Wasm, and optimized Wasm across fresh local processes.
benchmark:
    python3 tools/examples.py benchmark .cache/receipts

# Exercise the pinned Go and TinyGo compiler/glue/Wrangler matrix on loopback.
go-upgrades:
    python3 tools/go_upgrades.py .cache/go-upgrades.json

# Prepare two distinct Rust releases and test their D1 rollback locally.
rollback-preflight package_dir:
    python3 tools/staging_rollback.py local '{{package_dir}}' '{{package_dir}}/local-receipt.json'
