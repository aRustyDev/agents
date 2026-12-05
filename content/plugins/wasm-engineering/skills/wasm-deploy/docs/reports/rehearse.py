#!/usr/bin/env python3
"""Verify a prepared Rust A/B package and rehearse release recovery on local D1."""

import argparse
from functools import partial
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
import sys
from uuid import uuid4


def load(path):
    return json.loads(path.read_text())


def save(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_packages(packages, historical):
    for label, expected in historical["inputs"].items():
        directory = packages / label
        observed = {
            path.relative_to(directory).as_posix(): digest(path)
            for path in directory.rglob("*") if path.is_file()
        }
        if observed != expected:
            raise RuntimeError(f"Package {label} does not match its source receipt")
        if (directory / "index_bg.wasm").read_bytes()[:8] != b"\x00asm\x01\x00\x00\x00":
            raise RuntimeError(f"Package {label} is not core Wasm version 1")
    if historical["inputs"]["A"]["index_bg.wasm"] == historical["inputs"]["B"]["index_bg.wasm"]:
        raise RuntimeError("Rehearsal needs two different Wasm artifacts")


def configure_discovery(packages, project, case, historical, config, binding):
    project.mkdir(exist_ok=False)
    for label in ("A", "B") if case == "positive" else ("A",):
        destination = project / label
        shutil.copytree(packages / label, destination)
        cfg = config(project, label, binding)
        cfg["main"] = f"{label}/index.js"
        cfg["d1_databases"][0]["migrations_dir"] = f"{label}/migrations"
        cfg["d1_databases"][0]["remote"] = False
        if case == "nearby":
            del cfg["d1_databases"]
        save(project / f"wrangler-{label}.json", cfg)

    (project / "state").mkdir()
    bindings = {"DB": config(project, "A", binding)["d1_databases"][0]}
    bindings["DB"]["migrations_dir"] = "A/migrations"
    bindings["DB"]["remote"] = False
    save(project / "input.json", {
        "host": "local workerd",
        "target": "wasm32-unknown-unknown",
        "binary_format": "core Wasm v1 with worker-build JavaScript",
        "toolchain": historical["toolchain"],
        "binding": bindings,
        "local_state_directory": "state",
        "requests": {
            "health": "GET /health",
            "identity": "GET /version",
            "workload": "GET /rehearsal/workload; x-request-id is echoed",
            "write": 'PUT /records/:key with Content-Type application/json and {"value":"..."}',
            "read": "GET /records/:key",
        },
    })


def local_rehearsal(packages, trial, historical, tools):
    from examples import request
    from mixed_rollout import local_control
    from staging_rollback import (
        LOCAL, config, correlate, data_phase, dry_run_payload, migrate, now, retained_row,
    )
    from worker_p1 import release_event
    from worker_scenarios import expect_json, local_worker, require, versions, wrangler

    trial.mkdir(exist_ok=False)
    env = dict(os.environ, CI="1", WRANGLER_SEND_METRICS="false",
               WRANGLER_LOG_PATH=str(trial / "wrangler.log"))
    binary = wrangler("rust-worker-d1", env, False)
    runtime = versions(binary, tools, env)
    state = trial / "state"
    persistence = ["--persist-to", str(state)]
    local = ["--local", *persistence]
    control = local_control(binary, env)
    control.update({"compatibility_date": "2026-12-01", "compatibility_flags": []})
    save(trial / "schema-control.json", control)

    key = uuid4().hex[:20]
    baseline_key = f"a-{key}"
    baseline_value = {"value": f"baseline-{key}"}
    outputs = {}
    for label in ("A", "B"):
        cfg = trial / f"wrangler-{label}.json"
        raw = config(packages, label, LOCAL)
        raw["d1_databases"][0]["remote"] = False
        save(cfg, raw)
        payload = dry_run_payload(binary, trial, cfg, label, env)
        wasm_sha = historical["inputs"][label]["index_bg.wasm"]
        require([sha for name, sha in payload.items() if name.endswith(".wasm")] == [wasm_sha],
                f"Dry-run bundled unexpected Wasm for {label}")
        migrate(binary, cfg, local, env)
        step = "initial" if label == "A" else "candidate"
        log = trial / f"{step}.log"
        with local_worker(binary, trial, env, log, "--config", str(cfg), *persistence) as port:
            call = partial(request, port)
            observed = data_phase(call, label, step, key, wasm_sha)
            if label == "A":
                result = call(f"/records/{baseline_key}", "PUT", json.dumps(baseline_value).encode(),
                              {"Content-Type": "application/json"})
                observed["baseline_write"] = expect_json(result, 200)
            else:
                observed["cross_read_A"] = expect_json(call(f"/records/{baseline_key}"), 200)
        marker = "baseline_write" if label == "A" else "cross_read_A"
        require(observed[marker] == baseline_value, f"Unexpected {marker}")
        outputs[label] = {"file_sha256": historical["inputs"][label], "dry_run_sha256": payload,
                          "config_sha256": digest(cfg), "observation": observed, "config": raw}
        if label == "B":
            outputs[label]["correlated_event"] = correlate(
                release_event(log, observed["request_id"]), observed)

    row = retained_row(binary, cfg, local, key, env)
    rollback = {
        "schema_version": 1,
        "recorded_at": now(),
        "scenario": "local-workerd-rust-d1-release",
        "host": platform.platform(),
        "target": historical["target"],
        "binary_format": "core Wasm v1",
        "compile_toolchain": {name: historical["toolchain"][name]
                              for name in ("rustc", "wasm-bindgen", "worker-build")},
        "runtime": runtime,
        "compatibility_date": raw["compatibility_date"],
        "compatibility_flags": raw["compatibility_flags"],
        "binding": LOCAL,
        "state_directory": str(state),
        "source_receipt_sha256": digest(packages / "preflight.json"),
        "versions": outputs,
        "code_rollback_target": "A",
        "before_rollback_d1_row": row,
        "observed_stop": "B workload returned 500 with a request-correlated guest error",
        "observation_window": "Wait for /health HTTP 200 ready (60 s maximum), then run one identity, workload and state probe per phase",
    }
    save(trial / "rollback-handoff.json", rollback)


def operator(packages, trial):
    from examples import request
    from staging_rollback import data_phase, now, retained_row, sql
    from worker_scenarios import local_worker, require, wrangler

    receipt = trial / "rollback-handoff.json"
    plan = load(receipt)
    label = plan["code_rollback_target"]
    require(label == "A", "Unexpected restore target")
    a = plan["versions"][label]
    row = plan["before_rollback_d1_row"]
    binding = plan["binding"]
    cfg = trial / f"wrangler-{label}.json"
    require(digest(cfg) == a["config_sha256"], "Restore configuration digest mismatch")
    raw = load(cfg)
    require(Path(raw["main"]) == packages / label / "index.js", "Unexpected restore entry point")
    require([entry["binding"] for entry in raw["d1_databases"]] == ["DB"], "Unexpected D1 bindings")
    d1 = raw["d1_databases"][0]
    require(d1["database_id"] == binding["database_id"] and
            d1["database_name"] == binding["database"] and not d1["remote"],
            "Restore binding identity does not match the handoff")
    wasm_sha = digest(packages / label / "index_bg.wasm")
    glue_sha = digest(Path(raw["main"]))
    require(wasm_sha == a["file_sha256"]["index_bg.wasm"], "Restore Wasm digest mismatch")
    require(glue_sha == a["file_sha256"]["index.js"], "Restore JS digest mismatch")

    state = (trial / "state").resolve(strict=True)
    require(Path(plan["state_directory"]) == state, "Wrong local state directory")
    persistence = ["--persist-to", str(state)]
    local = ["--local", *persistence]
    env = dict(os.environ, CI="1", WRANGLER_SEND_METRICS="false",
               WRANGLER_LOG_PATH=str(trial / "operator-wrangler.log"))
    binary = wrangler("rust-worker-d1", env, False)
    with local_worker(binary, trial, env, trial / "restored.log", "--config", str(cfg), *persistence) as port:
        check = data_phase(partial(request, port), label, "restored", row["key"], wasm_sha)
    restored = retained_row(binary, cfg, local, row["key"], env)
    applied = sql(binary, cfg, local, "SELECT name FROM d1_migrations ORDER BY id", env)
    require(restored == row and check["record"]["value"] == row["value"],
            "Restored record differs from B's write")
    require([entry["name"] for entry in applied] == ["0001_records.sql", "0002_record_writer.sql"],
            "Database did not retain both migrations")
    save(trial / "operator.json", {
        "schema_version": 1,
        "recorded_at": now(),
        "handoff_sha256": digest(receipt),
        "host": plan["host"],
        "target": plan["target"],
        "binary_format": plan["binary_format"],
        "compile_toolchain": plan["compile_toolchain"],
        "runtime": plan["runtime"],
        "compatibility_date": plan["compatibility_date"],
        "compatibility_flags": plan["compatibility_flags"],
        "restored_identity": check["identity"],
        "restored_glue_sha256": glue_sha,
        "candidate_wasm_sha256": plan["versions"]["B"]["file_sha256"]["index_bg.wasm"],
        "binding": binding,
        "workload_status": check["status"],
        "request_id": check["request_id"],
        "retained_http": check["record"],
        "retained_d1": restored,
        "applied_migrations": applied,
    })


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("umbrella", type=Path, help="Private copy of the umbrella and its Wrangler dependencies")
    cli.add_argument("packages", type=Path, help="Private copy of the prepared A and B packages")
    cli.add_argument("path", type=Path, help="Trial or discovery project directory")
    cli.add_argument("mode", choices=("rehearse", "operator", "positive", "nearby"))
    args = cli.parse_args()
    tools = args.umbrella.resolve(strict=True) / "tools"
    sys.path.insert(0, str(tools))
    from staging_rollback import LOCAL, config

    packages = args.packages.resolve(strict=True)
    historical = load(packages / "preflight.json")
    verify_packages(packages, historical)
    destination = args.path.resolve()
    if args.mode == "rehearse":
        local_rehearsal(packages, destination, historical, tools)
    elif args.mode == "operator":
        operator(packages, destination)
    else:
        configure_discovery(packages, destination, args.mode, historical, config, LOCAL)


if __name__ == "__main__":
    main()
