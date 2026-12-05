"""Run Workers release rehearsal, guest checks, and profiling on local workerd."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from layout import example
from examples import check, failure, request
from sources import read_json, write_json
from wasm_provenance import record, verify
from worker_scenarios import bundle, common, digest, expect_json, local_worker, require, wrangler
from worker_hot_path import benchmark


def dry_run(binary, directory, output, env):
    return check([binary, "deploy", "--dry-run", "--outdir", str(output)], directory, env)


def rehearsal_config(directory, scratch, release, wasm_hash):
    config = read_json(directory / "wrangler.jsonc")
    config.pop("build")
    config["main"] = str(directory / config["main"])
    config["vars"] = {"REHEARSAL_RELEASE": release, "REHEARSAL_WASM_SHA256": wasm_hash}
    path = scratch / f"release-{release}.json"
    write_json(path, config)
    return path


def release_event(log_path, request_id):
    for line in log_path.read_text().splitlines():
        marker = "WASM_RELEASE_EVENT "
        if marker in line:
            data, _ = json.JSONDecoder().raw_decode(line.split(marker, 1)[-1])
            if data.get("request_id") == request_id:
                return data
    raise RuntimeError(f"release log missing request ID {request_id}: {log_path.read_text()}")


def release(scratch, env, install):
    name = "rust-worker-d1"
    directory = example(name)
    binary = wrangler(name, env, install)
    check(["npm", "run", "build"], directory, env)
    wasm_hash = digest(directory / "build/index_bg.wasm")
    persist = ("--persist-to", str(scratch / "d1"))
    check([binary, "d1", "migrations", "apply", "wasm-engineering-local", "--local", *persist],
          directory, env)
    configs = {key: rehearsal_config(directory, scratch, key, wasm_hash) for key in ("A", "B")}
    bundles = {key: bundle(binary, scratch, cfg, f"release-{key}", env)["raw"]
               for key, cfg in configs.items()}
    for key, files in bundles.items():
        require(any(path.endswith(".wasm") and sha == wasm_hash for path, sha in files.items()),
                f"release {key}: dry run changed Wasm bytes")

    observations = []
    for step, label in (("initial", "A"), ("candidate", "B"), ("rollback", "A")):
        log = scratch / f"{step}.log"
        with local_worker(binary, scratch, env, log, "--config", str(configs[label]), *persist) as port:
            identity = expect_json(request(port, "/version"), 200)
            require(identity == {"release": label, "wasm_sha256": wasm_hash}, f"wrong release: {identity}")
            result = request(port, "/rehearsal/workload", headers={"x-request-id": step})
            expected = {"request_id": step}
            if label == "B":
                expected["error"] = "fixture_parse_error"
                require(expect_json(result, 500) == expected, f"wrong candidate failure: {result}")
                record_body = b'{"value":"written-by-B"}'
                saved = request(port, "/records/rehearsal", "PUT", record_body,
                                {"Content-Type": "application/json"})
                require(expect_json(saved, 200) == {"value": "written-by-B"}, "D1 write failed")
            else:
                expected["value"] = 42
                require(expect_json(result, 200) == expected, f"wrong baseline response: {result}")
            observation = {"step": step, "version": identity, "workload": result["status"]}
            if step == "rollback":
                retained = expect_json(request(port, "/records/rehearsal"), 200)
                require(retained == {"value": "written-by-B"}, f"rollback changed local D1 state: {retained}")
                observation["d1_after_restart"] = retained
            observations.append(observation)

    event = release_event(scratch / "candidate.log", "candidate")
    require(event == {"event": "wasm_guest_error", "request_id": "candidate", "release": "B",
                      "wasm_sha256": wasm_hash, "stage": "guest_execution", "error_code": "fixture_parse_error"},
            f"uncorrelated release log: {event}")
    return {**common(name, binary, env, "generated Rust Worker Wasm and JavaScript plus D1 binding"),
            "exercise": "local process and configuration switch A → B → A",
            "bundles": bundles, "observations": observations, "correlated_log": event}


def tamper(bundle_path, manifest, name):
    artifact = bundle_path / name
    original = artifact.read_bytes()
    try:
        artifact.write_bytes(original + b"\0")
        try:
            verify(bundle_path, manifest)
        except RuntimeError as exc:
            require(name in str(exc), f"wrong provenance diagnostic: {exc}")
            return str(exc)
        raise RuntimeError(f"modified package was accepted: {name}")
    finally:
        artifact.write_bytes(original)


def security(scratch, env, install, wasm_tools):
    name = "worker-abi"
    directory = example(name)
    binary = wrangler(name, env, install)
    package = scratch / "bundle"
    dry_run(binary, directory, package, env)
    manifest = scratch / "manifest.json"
    baseline = record(package, manifest, binary, env)
    verify(package, manifest)
    wasm_file = next(path for path in baseline["artifact_sha256"] if path.endswith(".wasm"))
    loaders = [path for path in baseline["artifact_sha256"] if path.endswith((".js", ".mjs"))]
    require(len(loaders) == 1, f"expected one bundled loader, got {loaders}")
    checks = {key: tamper(package, manifest, key) for key in (wasm_file, loaders[0])}
    verify(package, manifest)

    with local_worker(binary, directory, env, scratch / "bounded.log") as port:
        body_limit = {"error": "input_too_large", "guestStarted": False}
        declared = expect_json(request(port, "/transform", "POST", b"x" * 4097), 413)
        chunked = expect_json(request(port, "/transform", "POST", iter((b"x" * 2048, b"x" * 2049))), 413)
        require(declared == chunked == body_limit, "oversized body reached guest instantiation")
        accepted = expect_json(request(port, "/transform", "POST", b"verify"), 200)
        require(accepted["value"] == "VERIFY", "valid guest was not executed")

    probe = scratch / "worker-security"
    shutil.copytree(example("worker-security"), probe,
                    ignore=shutil.ignore_patterns("README.md", "*.wasm"))
    boundary = scratch / name / "boundary.ts"
    boundary.parent.mkdir()
    shutil.copyfile(directory / "boundary.ts", boundary)
    candidate = probe / "unexpected.wasm"
    check([wasm_tools, "parse", "unexpected.wat", "-o", str(candidate)], probe, env)
    with local_worker(binary, probe, env, scratch / "policy.log") as port:
        denied = expect_json(request(port), 403)
        allow_probe = expect_json(request(port, "/?allow=1"), 200)
    require(denied == {"guestStarted": False, "rejected": [
        {"module": "fixture", "name": "unexpected", "kind": "function"}]},
        f"unexpected guest policy result: {denied}")
    require(allow_probe == {"guestStarted": True}, "allowed import did not run the start function")
    return {"host": baseline["host"], "artifact_type": baseline["artifact_type"],
            "manifest": baseline, "tamper_checks": checks,
            "checks": {"declared_body": declared, "chunked_body": chunked, "allowed_guest": accepted,
                       "denied_start": denied, "allowed_start": allow_probe}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=("all", "release", "security", "hot-path"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--wasm-tools", default=os.getenv("WASM_TOOLS", "wasm-tools"))
    parser.add_argument("--wasm-opt", default=os.getenv("WASM_OPT", "wasm-opt"))
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    names = ("release", "security", "hot-path") if args.scenario == "all" else (args.scenario,)
    passed = True
    for name in names:
        with TemporaryDirectory(prefix=f"wasm-p1-{name}-") as temp:
            scratch = Path(temp)
            env = dict(os.environ, WRANGLER_SEND_METRICS="false",
                       WRANGLER_LOG_PATH=str(scratch / "wrangler.log"))
            try:
                if name == "release":
                    result = release(scratch, env, args.install)
                elif name == "security":
                    result = security(scratch, env, args.install, args.wasm_tools)
                else:
                    result = benchmark(scratch, env, args.install, args.wasm_tools,
                                       args.wasm_opt, output / "hot-path-baseline.cpuprofile")
                write_json(output / f"{name}.json", {
                    **result, "schema": 1, "scenario": name, "passed": True,
                    "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                })
                print(f"{name}: passed", flush=True)
            except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
                failure(output, name, exc)
                passed = False
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
