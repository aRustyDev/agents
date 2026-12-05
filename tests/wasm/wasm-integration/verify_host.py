#!/usr/bin/env python3
"""Check pinned Wasm pairs in isolated Wrangler consumers over local HTTP."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import socket
import subprocess
from threading import Barrier
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parents[2] / "content/skills/wasm-engineering/examples"


def sha256(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


class Evidence:
    def __init__(self, directory):
        self.directory = directory
        self.commands = []

    def run(self, directory, *command):
        result = subprocess.run(command, cwd=directory, capture_output=True, text=True, timeout=120)
        self.commands.append({"cwd": str(directory), "command": shlex.join(command),
                              "exit_code": result.returncode, "stdout": result.stdout,
                              "stderr": result.stderr})
        result.check_returncode()
        return result.stdout.strip()

    def serve(self, project, label, requests):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        command = ["./node_modules/.bin/wrangler", "dev", "--local", "--ip", "127.0.0.1",
                   "--port", str(port), "--inspector-port", "0"]
        log_path = self.directory / f"{label}.log"
        entry = {"cwd": str(project), "command": shlex.join(command), "log": log_path.name}
        self.commands.append(entry)
        with log_path.open("w") as log:
            process = subprocess.Popen(command, cwd=project, stdout=log, stderr=subprocess.STDOUT,
                                       start_new_session=True)
            try:
                for _ in range(150):
                    if "Ready on" in log_path.read_text():
                        break
                    if process.poll() is not None:
                        raise RuntimeError(f"Wrangler exited early, see {log_path}")
                    time.sleep(0.2)
                else:
                    raise TimeoutError(f"Wrangler startup timed out, see {log_path}")
                return requests(base)
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGINT)
                try:
                    entry["exit_code"] = process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    entry["exit_code"] = process.wait()


def request(base, path, status, body):
    start = time.monotonic_ns()
    try:
        response = urlopen(base + path, timeout=10)
    except HTTPError as error:
        response = error
    except URLError as error:
        raise RuntimeError(f"Failed to request {base + path}: {error}") from error
    with response:
        result = {"url": base + path, "status": response.status, "body": response.read().decode(),
                  "start_ns": start, "end_ns": time.monotonic_ns()}
    assert result["status"] == status and result["body"] == body, result
    return result


def exercise_add_requests(base, changed_path):
    hits = [request(base, "/", 200, "42") for _ in range(2)]
    barrier = Barrier(4)

    def concurrent(_):
        barrier.wait(timeout=10)
        return request(base, "/", 200, "42")

    with ThreadPoolExecutor(max_workers=4) as pool:
        overlap = list(pool.map(concurrent, range(4)))
    assert max(hit["start_ns"] for hit in overlap) < min(hit["end_ns"] for hit in overlap)
    return {"sequential": hits, "overlap": overlap,
            "changed_operand": request(base, changed_path, 200, "43"),
            "original_operands": request(base, "/", 200, "42")}


def prepare(project, fixture):
    project.mkdir()
    for name in ("package.json", "package-lock.json", "wrangler.jsonc"):
        shutil.copyfile(fixture / name, project / name)
    # Copy the lock-resolved dependency tree into scratch. Replay can install from the locks.
    shutil.copytree(fixture / "node_modules", project / "node_modules", symlinks=True)


def bundle(evidence, project, input_wasm):
    relpath = str(input_wasm.relative_to(project))
    evidence.run(project, "wasm-tools", "validate", relpath)
    inventory = evidence.run(project, "node", "--input-type=module", "-e", '''
import { readFileSync } from "node:fs";
const module = new WebAssembly.Module(readFileSync(process.argv[1]));
console.log(JSON.stringify({imports: WebAssembly.Module.imports(module),
                            exports: WebAssembly.Module.exports(module)}));
''', relpath)
    evidence.run(project, "./node_modules/.bin/wrangler", "deploy", "--dry-run", "--outdir", "dist")
    sidecar, = sorted((project / "dist").glob("*.wasm"))
    config = json.loads((project / "wrangler.jsonc").read_text())
    entry = project / "dist" / (Path(config["main"]).stem + ".js")
    assert sidecar.name in entry.read_text(), f"Emitted entry does not import {sidecar.name}"
    assert sha256(input_wasm) == sha256(sidecar), sidecar
    lock = json.loads((project / "package-lock.json").read_text())["packages"]
    for pkg in ("wrangler", "workerd"):
        installed = json.loads((project / "node_modules" / pkg / "package.json").read_text())["version"]
        assert installed == lock[f"node_modules/{pkg}"]["version"], (pkg, installed)
    return {
        "host": "local workerd HTTP on loopback",
        "binary_format": "core Wasm",
        "compatibility_date": config["compatibility_date"],
        "compatibility_flags": config.get("compatibility_flags", []),
        "wrangler": evidence.run(project, "./node_modules/.bin/wrangler", "--version"),
        "workerd_package": lock["node_modules/workerd"]["version"],
        "workerd": evidence.run(project, "./node_modules/.bin/workerd", "--version"),
        "input_wasm_sha256": sha256(input_wasm),
        "bundled_wasm_sha256": sha256(sidecar),
        "bundled_entry_sha256": sha256(entry),
        "bundled_wasm": str(sidecar.relative_to(project)),
        **json.loads(inventory),
    }


def check_tinygo(root, producer, shim, evidence):
    project = root / "consumer"
    prepare(project, EXAMPLES / "tinygo")
    loader = project / "worker.ts"
    working = (HERE / "fixtures/worker.ts").read_text()
    loader.write_text(working)
    (project / "build").mkdir()
    for filename in ("main.wasm", "wasm_exec.js"):
        shutil.copyfile(producer / filename, project / "build" / filename)
        assert sha256(producer / filename) == sha256(project / "build" / filename)
    assert sha256(shim) == sha256(project / "build/wasm_exec.js"), "TinyGo shim mismatch"
    result = bundle(evidence, project, project / "build/main.wasm")
    exported = {row["name"]: row["kind"] for row in result["exports"]}
    assert exported.get("_initialize") == exported.get("add") == "function"
    assert "_start" not in exported
    bundled = (project / "dist/worker.js").read_text()
    assert re.search(r"go\.run\(instance\)", bundled)
    assert re.search(r"add\(left, right\)", bundled)
    source_map = json.loads((project / "dist/worker.js.map").read_text())
    inlined_shim, = [
        content for name, content in zip(source_map["sources"], source_map["sourcesContent"])
        if name.endswith("/wasm_exec.js")
    ]
    assert hashlib.sha256(inlined_shim.encode()).hexdigest() == sha256(shim)
    result.update({"target": "wasm", "build_mode": "c-shared", "producer": str(producer),
                   "shim_sha256": sha256(shim), "loader_sha256": sha256(loader),
                   "state_lifetime": "Fresh TinyGo Go and guest instance per request"})

    result["requests"] = evidence.serve(
        project, "tinygo", lambda base: exercise_add_requests(base, "/?right=24"))

    original = "const instance = await WebAssembly.instantiate(reactor, go.importObject);"
    assert working.count(original) == 1
    control = """const imports = { ...go.importObject };
    const gojs = { ...imports.gojs };
    delete gojs["runtime.sleepTicks"];
    imports.gojs = gojs;
    let instance: WebAssembly.Instance;
    try {
      instance = await WebAssembly.instantiate(reactor, imports);
    } catch (error) {
      if (!(error instanceof WebAssembly.LinkError) ||
          !error.message.includes("runtime.sleepTicks")) throw error;
      console.error(error);
      return new Response("instantiate: LinkError: gojs.runtime.sleepTicks", { status: 500 });
    }"""
    loader.write_text(working.replace(original, control))
    try:
        result["missing_import"] = evidence.serve(
            project, "missing-import", lambda base: request(
                base, "/", 500, "instantiate: LinkError: gojs.runtime.sleepTicks"))
    finally:
        loader.write_text(working)
    result["restored_loader"] = evidence.serve(
        project, "tinygo-restored", lambda base: request(base, "/", 200, "42"))
    assert sha256(loader) == result["loader_sha256"]
    return result


def check_rust(root, evidence):
    fixture = EXAMPLES / "rust-worker"
    historical = json.loads((fixture / "receipt.json").read_text())
    project = root / "rust-consumer"
    prepare(project, fixture)
    shutil.copytree(fixture / "build", project / "build")
    wasm = project / historical["artifact"]["path"]
    assert sha256(wasm) == historical["artifact"]["sha256"]
    # Serve the pinned generated output by its normal entry, with the build hook omitted.
    config_path = project / "wrangler.jsonc"
    config = json.loads(config_path.read_text())
    del config["build"]
    config_path.write_text(json.dumps(config, indent=2) + "\n")
    result = bundle(evidence, project, wasm)
    result.update({"target": "wasm32-unknown-unknown", "producer_versions": historical["versions"],
                   "producer_receipt_sha256": sha256(fixture / "receipt.json"),
                   "generated_entry_sha256": sha256(project / "build/index.js"),
                   "guest_built_in_this_run": False})
    result["requests"] = evidence.serve(project, "rust-worker", lambda base: [
        request(base, "/", 200, "42"), request(base, "/", 200, "42")])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scratch", type=Path, help="New output directory")
    parser.add_argument("producer", type=Path, help="Build producer directory with main.wasm and wasm_exec.js")
    parser.add_argument("compiler_shim", type=Path, help="Release-matched targets/wasm_exec.js")
    parser.add_argument("--tinygo-only", action="store_true", help="Repeat just the TinyGo handoff")
    args = parser.parse_args()
    root = args.scratch.resolve()
    root.mkdir()
    evidence = Evidence(root)
    report = {"schema_version": 1, "commands": evidence.commands, "checks": {}}
    cases = {"tinygo": lambda: check_tinygo(root, args.producer.resolve(), args.compiler_shim.resolve(), evidence)}
    if not args.tinygo_only:
        cases["rust_worker"] = lambda: check_rust(root, evidence)
    failures = []
    for name, verify in cases.items():
        try:
            report["checks"][name] = verify()
        except Exception as error:
            failures.append(name)
            report["checks"][name] = {"error": f"{type(error).__name__}: {error}"}
    (root / "host-evidence.json").write_text(json.dumps(report, indent=2) + "\n")
    if failures:
        parser.exit(1, f"Host checks failed: {', '.join(failures)}. See {root}/host-evidence.json\n")


if __name__ == "__main__":
    main()
