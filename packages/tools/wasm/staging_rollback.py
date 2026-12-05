"""Prepare and test immutable Rust Worker A/B payloads locally, or rehearse on approved staging."""
import argparse
from datetime import datetime, timezone
from functools import partial
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from uuid import uuid4

from layout import example
from examples import check, request
from sources import read_json, write_json
from worker_p1 import release_event
from worker_scenarios import bundle, digest, expect_json, local_worker, require, versions, wrangler

FIXTURE = example("rust-worker-d1")
BASE = FIXTURE / "migrations/0001_records.sql"
EXPAND = example("worker-release/staging/0002_record_writer.sql")
LOCAL = {"worker": "wasm-rollback-staging", "database": "wasm-rollback-staging",
         "database_id": "00000000-0000-4000-8000-000000000001"}
LABELS = ("A", "B")
MARKER = "WASM_RELEASE_EVENT "


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def migrations(label):
    return (BASE,) if label == "A" else (BASE, EXPAND)


def file_hashes(directory):
    return {p.relative_to(directory).as_posix(): digest(p)
            for p in sorted(directory.rglob("*")) if p.is_file()}


def config(root, label, target):
    directory = root / label
    result = {"name": target["worker"], "main": str(directory / "index.js"),
              "compatibility_date": read_json(FIXTURE / "wrangler.jsonc")["compatibility_date"],
              "compatibility_flags": [],
              "vars": {"REHEARSAL_RELEASE": label, "REHEARSAL_WASM_SHA256": digest(directory / "index_bg.wasm")},
              "workers_dev": False, "preview_urls": False, "observability": {"enabled": True},
              "d1_databases": [{"binding": "DB", "database_name": target["database"],
                                "database_id": target["database_id"], "migrations_dir": str(directory / "migrations")}]}
    if "account_id" in target:
        result["account_id"] = target["account_id"]
    return result


def dry_run_payload(binary, directory, cfg, label, env):
    files = bundle(binary, directory, cfg, label, env)["raw"]
    return {k: v for k, v in files.items() if k.endswith((".js", ".wasm"))}


def data_phase(call, label, step, key, sha):
    version = expect_json(call("/version"), 200)
    require(version == {"release": label, "wasm_sha256": sha}, f"wrong release {version}")
    rid = step + "-" + key
    res = call("/rehearsal/workload", headers={"x-request-id": rid})
    expected = {"request_id": rid, **({"error": "fixture_parse_error"} if label == "B" else {"value": 42})}
    require(expect_json(res, 500 if label == "B" else 200) == expected, "wrong guest result")
    record = {"value": "written-" + key}
    if label == "B":
        saved = call("/records/" + key, "PUT", json.dumps(record).encode(), {"Content-Type": "application/json"})
        require(expect_json(saved, 200) == record, "B write failed")
    if step == "restored":
        require(expect_json(call("/records/" + key), 200) == record, "A cannot read B record")
    return {"step": step, "identity": version, "status": res["status"], "request_id": rid,
            "record": record if step != "initial" else None}


def correlate(event, obs):
    expected = {"event": "wasm_guest_error", "stage": "guest_execution", "error_code": "fixture_parse_error",
                "request_id": obs["request_id"], **obs["identity"]}
    require(event == expected, "guest log did not match the failing request/build")
    return event


def sql(binary, cfg, flags, statement, env):
    output = check([binary, "d1", "execute", "DB", "--config", str(cfg), *flags, "--command", statement, "--json"],
                   cfg.parent, env)
    response = json.loads(output)
    require(len(response) == 1 and response[0]["success"], "D1 query failed")
    return response[0]["results"]


def migrate(binary, cfg, flags, env):
    check([binary, "d1", "migrations", "apply", "DB", "--config", str(cfg), *flags], cfg.parent, env)


def retained_row(binary, cfg, flags, key, env):
    require(bool(re.fullmatch("[a-f0-9]{20}", key)), "invalid rehearsal record key")
    rows = sql(binary, cfg, flags, f"SELECT key,value,writer FROM records WHERE key='{key}'", env)
    require(rows == [{"key": key, "value": "written-" + key, "writer": "B"}], "missing B schema or B record")
    return rows[0]


def prepare(root, binary, env):
    root.mkdir(parents=True, exist_ok=False)
    manifest = {}
    with tempfile.TemporaryDirectory(prefix="wasm-stage-build-") as scratch:
        src = Path(scratch)
        for name in ("Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "package.json"):
            shutil.copyfile(FIXTURE / name, src / name)
        shutil.copytree(FIXTURE / "src", src / "src")
        for label in LABELS:
            directory = root / label
            (directory / "migrations").mkdir(parents=True)
            check(["npm", "run", "build"], src, dict(env, WASM_REHEARSAL_BUILD=label, CARGO_TARGET_DIR=str(src / "target")))
            for name in ("index.js", "index_bg.wasm"):
                shutil.copyfile(src / "build" / name, directory / name)
            for path in migrations(label):
                shutil.copyfile(path, directory / "migrations" / path.name)
            manifest[label] = file_hashes(directory)
    require(manifest["A"]["index_bg.wasm"] != manifest["B"]["index_bg.wasm"], "A and B need distinct guest bytes")
    key = uuid4().hex[:20]
    host = versions(binary, FIXTURE, env)
    with tempfile.TemporaryDirectory(prefix="wasm-stage-test-") as scratch:
        temp = Path(scratch)
        persist = ["--persist-to", str(temp / "state")]
        local = ["--local", *persist]
        observations, payloads = [], {}
        for step, label in (("initial", "A"), ("candidate", "B"), ("restored", "A")):
            cfg = temp / (label + ".json")
            write_json(cfg, config(root, label, LOCAL))
            sha = manifest[label]["index_bg.wasm"]
            if step != "restored":
                payloads[label] = dry_run_payload(binary, temp, cfg, label, env)
                staged_cfg = temp / ("staging-" + label + ".json")
                write_json(staged_cfg, config(root, label, {**LOCAL, "account_id": "0" * 32}))
                require(dry_run_payload(binary, temp, staged_cfg, "staging-" + label, env) == payloads[label],
                        "staging configuration changed upload payloads")
                require([v for k, v in payloads[label].items() if k.endswith(".wasm")] == [sha], "dry-run digest mismatch")
                migrate(binary, cfg, local, env)
            log = temp / (step + ".log")
            with local_worker(binary, temp, env, log, "--config", str(cfg), *persist) as port:
                obs = data_phase(partial(request, port), label, step, key, sha)
            observations.append(obs)
            if label == "B":
                event = correlate(release_event(log, obs["request_id"]), obs)
        retained = retained_row(binary, cfg, local, key, env)
    return {"schema": 1, "scenario": "staging-rollback-local", "passed": True, "recorded_at": now(),
            "host": "local workerd with local D1", "target": "wasm32-unknown-unknown",
            "toolchain": {**host, **{k: check([k, "--version"], FIXTURE, env)
                                    for k in ("rustc", "worker-build", "wasm-bindgen")}},
            "compatibility_date": config(root, "A", LOCAL)["compatibility_date"], "compatibility_flags": [],
            "binding": "DB", "inputs": manifest, "dry_run_payloads": payloads, "observations": observations,
            "staging_config_dry_runs_matched": True, "correlated_event": event, "d1_after_rollback": retained,
            "hosted_status": "awaiting approval; no staging operations executed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    local = modes.add_parser("local", help="compile A/B, dry-run packages and run local A/B/A checks")
    local.add_argument("package_dir", type=Path, help="new directory to retain verified A/B inputs")
    local.add_argument("receipt", type=Path)
    hosted = modes.add_parser("staging", help="execute only after explicit staging approval")
    hosted.add_argument("package_dir", type=Path)
    hosted.add_argument("target", type=Path)
    hosted.add_argument("receipt", type=Path)
    hosted.add_argument("--approved-worker", required=True)
    args = parser.parse_args()
    root = args.package_dir.resolve()
    with tempfile.TemporaryDirectory(prefix="wasm-release-logs-") as log:
        env = dict(os.environ, CI="1", WRANGLER_SEND_METRICS="false", WRANGLER_LOG_PATH=log + "/wrangler.log")
        binary = wrangler("rust-worker-d1", env, False)
        if args.mode == "local":
            result = prepare(root, binary, env)
            write_json(root / "preflight.json", result)
            write_json(args.receipt, result)
        else:
            from hosted_rollback import rehearse
            rehearse(root, read_json(args.target), args.approved_worker, args.receipt.resolve(), binary, env)
    print(args.receipt)


if __name__ == "__main__":
    main()
