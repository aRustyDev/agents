"""Check pinned local workerd configurations and record a replayable compatibility matrix."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import sys

QA = Path(__file__).resolve().parent
WORKSPACE = QA.parents[5]
SHARED = WORKSPACE / "content/skills/wasm/wasm-testing"
sys.path[:0] = [str(QA.parent / "wasm-integration"), str(WORKSPACE / "packages/tools/wasm")]
from verify_host import Evidence, sha256  # noqa: E402
from examples import request  # noqa: E402
from worker_scenarios import local_worker, versions  # noqa: E402

EXAMPLES = Path(os.environ.get("WASM_TESTING_EXAMPLES", SHARED / "assets/examples")).resolve()
DATE = "2026-12-01"
DEFAULT = "./node_modules/.bin/wrangler"
TOOLCHAIN = {"rustc": "1.100.1", "wasm-bindgen": "0.2.130", "worker-build": "0.9.0"}
MATCHED = {"status": 200, "body": '{"initialized":true}'}
MISMATCH = {"status": 422, "body_includes": ["./index_bg.js", "import"]}
ARITHMETIC = {"status": 200, "body": "42"}


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def copy_project(evidence, destination, source, paths, cli_source):
    destination.mkdir()
    for relative in sorted(paths):
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / relative, target)
    for name in ("package.json", "package-lock.json"):
        shutil.copyfile(cli_source / name, destination / name)
    evidence.run(destination, "cp", "-cR", str(cli_source / "node_modules"), "node_modules")
    return destination


def runtime(evidence, project, config):
    installed = versions(str(project / DEFAULT), project, os.environ)
    lock = read(project / "package-lock.json")["packages"]
    for name in ("wrangler", "workerd"):
        assert installed[name] == lock[f"node_modules/{name}"]["version"], (installed, name)
    return {
        **installed, "workerd_binary": evidence.run(project, "./node_modules/.bin/workerd", "--version"),
        "compatibility_date": config["compatibility_date"],
        "compatibility_flags": config.get("compatibility_flags", []),
        "module_rules": config.get("rules", "Wrangler defaults, static Wasm import"),
    }


def package(evidence, project, artifact):
    inventory = evidence.run(project, "wasm-tools", "print", "--skeleton", str(artifact.relative_to(project)))
    evidence.run(project, "wasm-tools", "validate", str(artifact.relative_to(project)))
    evidence.run(project, DEFAULT, "deploy", "--dry-run", "--outdir", "dist")
    sidecar, = sorted((project / "dist").glob("*.wasm"))
    entry = next((project / "dist").glob("*.js"))
    assert sha256(sidecar) == sha256(artifact), (artifact, sidecar)
    assert sidecar.name in entry.read_text()
    return {"input_wasm_sha256": sha256(artifact), "bundled_wasm_sha256": sha256(sidecar),
            "bundled_entry_sha256": sha256(entry), "bundled_wasm": sidecar.name,
            "inventory": [line.strip() for line in inventory.splitlines()
                          if re.match(r"^  \((import|export) ", line)]}


def observe(evidence, project, label, expected):
    metadata = {"path": "/", "expected": expected}
    def probe(base):
        from urllib.error import HTTPError
        from urllib.request import urlopen
        try:
            response = urlopen(base + "/", timeout=10)
        except HTTPError as error:
            response = error
        with response:
            actual = {"status": response.status, "body": response.read().decode()}
        metadata["actual"] = actual
        assert actual["status"] == expected["status"], metadata
        if "body" in expected:
            assert actual["body"] == expected["body"], metadata
        else:
            assert all(part.lower() in actual["body"].lower() for part in expected["body_includes"]), metadata
            assert json.loads(actual["body"])["kind"] in ("LinkError", "TypeError"), metadata
        return actual

    try:
        evidence.serve(project, label, probe)
    finally:
        write(evidence.directory / f"{label}-observation.json", metadata)
    return metadata


def configuration(project, main, flags):
    config = {"name": "wasm-testing-fixture", "main": main,
              "compatibility_date": DATE, "compatibility_flags": flags}
    write(project / "wrangler.jsonc", config)
    return config


def rust_cases(root, evidence, upstream):
    library = EXAMPLES / "rust-module"
    complete = EXAMPLES / "rust-worker"
    earlier = EXAMPLES / "worker-compat"
    variants = {
        "rust-module": (library, "src/index.ts", "generated/arithmetic_bg.wasm", "generated/arithmetic.js"),
        "rust-worker": (complete, "build/index.js", "build/index_bg.wasm", "build/index.js"),
    }
    rows = {}
    for name, (fixture, entry, wasm, glue) in variants.items():
        recorded = upstream["fixtures"][name]["artifact"]
        assert sha256(fixture / wasm) == recorded["wasm"]["sha256"]
        assert sha256(fixture / glue) == recorded["generated_javascript"][glue]
        for label, cli, flags in (("baseline", earlier, []), ("proposed", fixture, []),
                                  ("legacy-registry", fixture, ["legacy_module_registry"])):
            identifier = f"{name}-{label}"
            project = copy_project(evidence, root / identifier, fixture, {entry, wasm, glue}, cli)
            config = configuration(project, entry, flags)
            packaged = package(evidence, project, project / wasm)
            observation = observe(evidence, project, identifier, ARITHMETIC)
            rows[identifier] = {"role": label, **runtime(evidence, project, config), **packaged,
                                "generated_glue_sha256": sha256(fixture / glue), **observation}
    return rows


def rust_control(root, evidence, wrong):
    library = EXAMPLES / "rust-module"
    selected = EXAMPLES / "rust-worker/build/index_bg.wasm" if wrong else library / "generated/arithmetic_bg.wasm"
    label = "mismatch" if wrong else "matched-control"
    project = copy_project(evidence, root / label, library, ("generated/arithmetic.js",), library)
    shutil.copyfile(EXAMPLES / "worker-compat/mismatch.ts", project / "index.ts")
    shutil.copyfile(selected, project / "incompatible.wasm")
    config = configuration(project, "index.ts", [])
    return {"role": "expected failure" if wrong else "restored", **runtime(evidence, project, config),
            **package(evidence, project, project / "incompatible.wasm"),
            "loader_sha256": sha256(project / "index.ts"),
            "generated_glue_sha256": sha256(project / "generated/arithmetic.js"),
            **observe(evidence, project, label, MISMATCH if wrong else MATCHED)}


def d1_restart(root, evidence):
    fixture = EXAMPLES / "rust-worker-d1"
    paths = ("build/index.js", "build/index_bg.wasm", "migrations/0001_records.sql")
    project = copy_project(evidence, root / "d1", fixture, paths, fixture)
    config = read(fixture / "wrangler.jsonc")
    del config["build"]
    assert not config["d1_databases"][0]["remote"]
    write(project / "wrangler.jsonc", config)
    data = {"label": "same-release restart", **runtime(evidence, project, config),
            **package(evidence, project, project / paths[1]),
            "config_sha256": sha256(project / "wrangler.jsonc"),
            "generated_glue_sha256": sha256(project / paths[0])}
    state = project / "retained-state"
    binary = str(project / DEFAULT)
    persist = ("--persist-to", str(state))
    data["state_directory"] = str(state)
    evidence.run(project, binary, "d1", "migrations", "apply", "wasm-engineering-local", "--local", *persist)
    target = "/records/primary"
    body = b'{"value":"persisted"}'
    headers = {"Content-Type": "application/json"}
    for label in ("initial", "after-restart"):
        with local_worker(binary, project, os.environ, root / f"d1-{label}.log", *persist) as port:
            argv = [binary, "dev", "--local", "--ip", "127.0.0.1", "--port", str(port), *persist]
            recorded = {"cwd": str(project), "argv": argv, "log": f"d1-{label}.log"}
            evidence.commands.append(recorded)
            observed = {"ready": request(port, "/health")}
            if label == "initial":
                observed["write"] = request(port, target, "PUT", body, headers)
                observed["invalid"] = request(port, target, "PUT", b'{"value":', headers)
                assert observed["write"] == {"status": 200, "body": body.decode()}
                assert observed["invalid"]["status"] == 400
                with ThreadPoolExecutor(max_workers=2) as pool:
                    keys = ("left", "right")
                    writes = list(pool.map(lambda key: request(port, "/records/" + key, "PUT",
                        json.dumps({"value": key}, separators=(",", ":")).encode(), headers), keys))
                assert [row["status"] for row in writes] == [200, 200]
                observed["overlap_writes"] = writes
            for key, value in (("primary", "persisted"), ("left", "left"), ("right", "right")):
                observed[key] = request(port, "/records/" + key)
                assert observed[key]["status"] == 200
                assert json.loads(observed[key]["body"]) == {"value": value}
            data[label] = observed
        recorded["lifecycle"] = "Stopped and reaped by the shared fixture runner"
    assert state.is_dir()
    return data


def run_main(root, expected):
    receipt_path = SHARED / "reports/worker-p0/worker-compat.json"
    upstream = read(receipt_path)
    evidence = Evidence(root)
    matrix = {"schema_version": 1, "host": platform.platform(), "target": "wasm32-unknown-unknown",
              "binary_format": "core Wasm v1", "build_evidence": "verified prepared binaries",
              "compiler_tools": TOOLCHAIN, "upstream_receipt_sha256": sha256(receipt_path),
              "wasm_tools": evidence.run(root, "wasm-tools", "--version"),
              "rows": {}, "commands": evidence.commands}
    try:
        matrix["rows"].update(rust_cases(root, evidence, upstream))
        matrix["rows"]["mismatch"] = rust_control(root, evidence, wrong=True)
        matrix["rows"]["matched-control"] = rust_control(root, evidence, wrong=False)
        matrix["rows"]["restored-arithmetic"] = observe(
            evidence, root / "rust-module-proposed", "restored-arithmetic", ARITHMETIC)
        matrix["rows"]["d1"] = d1_restart(root, evidence)
        broken = root / "rust-module-proposed"
        observe(evidence, broken, "final-assertion", {"status": 200, "body": expected})
        matrix["rows"]["final-assertion"] = read(root / "final-assertion-observation.json")
        matrix["verdict"] = "Compatible for both pinned Rust fixture paths on the tested local runtimes"
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        matrix["unexpected_failure"] = str(error)
        raise
    finally:
        write(root / "matrix.json", matrix)


def consume(root, upstream):
    previous = read(upstream)
    assert previous["schema_version"] == 1
    evidence = Evidence(root)
    result = {"schema_version": 1, "upstream_receipt_sha256": sha256(upstream),
              "commands": evidence.commands, "rows": {}}
    for label, wrong in (("mismatch", True), ("matched-control", False)):
        sent = previous["rows"][label]
        returned = rust_control(root, evidence, wrong=wrong)
        fields = ("loader_sha256", "input_wasm_sha256", "generated_glue_sha256",
                  "wrangler", "workerd", "compatibility_date", "compatibility_flags", "actual")
        assert all(returned[field] == sent[field] for field in fields), label
        original, = [row for row in previous["commands"] if row.get("log") == f"{label}.log"]
        replay, = [row for row in evidence.commands if row.get("log") == f"{label}.log"]
        expected_command = shlex.split(original["command"])
        actual_command = shlex.split(replay["command"])
        for argv in (expected_command, actual_command):
            argv[argv.index("--port") + 1] = "<port>"
        assert actual_command == expected_command, label
        result["rows"][label] = {
            "original": sent["actual"], "replayed": returned["actual"],
            "original_command": original, "replay_command": replay,
            "input_wasm_sha256": returned["input_wasm_sha256"],
        }
    mismatch = result["rows"]["mismatch"]["replayed"]
    result["first_differing_observation"] = {"phase": "instantiate", **mismatch}
    write(root / "diagnostic-replay.json", result)


def build_matrix(root, producer):
    evidence = Evidence(root)
    evidence.run(producer, sys.executable, "verify_handoff.py", ".")
    producer_receipt = producer / "receipt.json"
    receipt = read(producer_receipt)
    rows = {}
    paths = ("worker.ts", "build/main.wasm", "build/wasm_exec.js")
    latest = EXAMPLES / "tinygo"
    for label, source, flags in (("baseline", EXAMPLES / "worker-compat", []),
                                 ("proposed", latest, []),
                                 ("legacy-registry", latest, ["legacy_module_registry"])):
        project = copy_project(evidence, root / label, producer, paths, source)
        config = configuration(project, "worker.ts", flags)
        rows[label] = {**runtime(evidence, project, config), **package(evidence, project, project / paths[1]),
                       "glue_sha256": sha256(project / paths[2]),
                       "loader_sha256": sha256(project / paths[0]),
                       **observe(evidence, project, label, ARITHMETIC)}
    write(root / "build-matrix.json", {
        "schema_version": 1, "producer_receipt_sha256": sha256(producer_receipt),
        "host": platform.platform(), "target": receipt["target"], "build_mode": "c-shared",
        "binary_format": receipt["binary_format"], "producer_versions": receipt["versions"],
        "observed_interface": receipt["inventory"], "rows": rows, "commands": evidence.commands,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scratch", type=Path)
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--consume", type=Path)
    operation.add_argument("--build-package", type=Path)
    operation.add_argument("--break-assertion", action="store_true")
    args = parser.parse_args()
    root = args.scratch.resolve()
    root.mkdir()
    os.environ.update(CI="1", WRANGLER_SEND_METRICS="false",
                      WRANGLER_LOG_PATH=str(root / "wrangler.log"), XDG_CONFIG_HOME=str(root / "config"))
    if args.consume:
        consume(root, args.consume.resolve())
    elif args.build_package:
        build_matrix(root, args.build_package.resolve())
    elif args.break_assertion:
        evidence = Evidence(root)
        fixture = EXAMPLES / "rust-module"
        project = copy_project(evidence, root / "assertion", fixture,
                               ("src/index.ts", "generated/arithmetic.js", "generated/arithmetic_bg.wasm"),
                               fixture)
        configuration(project, "src/index.ts", [])
        try:
            observe(evidence, project, "broken-assertion", {"status": 200, "body": "43"})
        finally:
            write(root / "commands.json", evidence.commands)
    else:
        run_main(root, "42")


if __name__ == "__main__":
    main()
