"""Run the Wasm diagnosis or consume its receipt in a new directory."""

import argparse
from datetime import datetime, timezone
from difflib import unified_diff
from hashlib import sha256
import json
from pathlib import Path
import platform
import shutil
import subprocess

QA = Path(__file__).resolve().parent
WORKSPACE = QA.parents[5]
EXAMPLE = WORKSPACE / "content/skills/wasm/wasm-debugging/assets/examples/diagnose"
EXPECTED_BINARY = "ea8c2b5365545435cce1001f182df11939ced3bb70512c8397361ba31ecc6549"
EXPECTED_ERROR = 'LinkError: WebAssembly.Instance(): Import #0 "fixture" "increment": function import requires a callable'
DIAGNOSE_ID = "0e6afa9f-f3b0-4d43-8718-8ca14361b27b"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(root, command, expected=0):
    result = subprocess.run(command, cwd=root, text=True, capture_output=True)
    if result.returncode != expected:
        raise RuntimeError(f"{command} exited {result.returncode}, expected {expected}\n"
                           f"{result.stdout}{result.stderr}")
    return {"command": command, "exit": result.returncode,
            "stdout": result.stdout, "stderr": result.stderr}


def check_link(record):
    assert EXPECTED_ERROR in record["stderr"], record["stderr"]
    return EXPECTED_ERROR


def check_worker_success(record):
    assert "[ PASS ] probe" in record["stderr"], record
    assert record["stdout"].strip() == "42", record


def apply_repair(root, patch):
    return run(root, ["patch", "-p0", "-i", str(patch.resolve())])


def stage_worker(root):
    shutil.copytree(QA / "fixtures/worker", root)
    shutil.copyfile(EXAMPLE / "core.wat", root / "core.wat")
    build = run(root, ["wasm-tools", "parse", "core.wat", "-o", "unit.wasm"])
    assert digest(root / "unit.wasm") == EXPECTED_BINARY
    return build


def versions(root):
    return {item: run(root, [item, "--version"]) for item in ("node", "wasm-tools", "workerd")}


def run_diagnosis(root):
    build = stage_worker(root)
    runtime = versions(root)
    assert runtime["node"]["stdout"].strip() == "v26.14.0"
    assert runtime["wasm-tools"]["stdout"].startswith("wasm-tools 1.264.0 ")
    assert runtime["workerd"]["stdout"].strip() == "workerd 2026-11-29"
    valid = run(root, ["wasm-tools", "validate", "unit.wasm"])
    imports = run(root, ["node", "--input-type=module", "-e",
                        "import fs from 'node:fs'; const m = new WebAssembly.Module(fs.readFileSync('unit.wasm')); "
                        "console.log(JSON.stringify(WebAssembly.Module.imports(m)));"])
    assert json.loads(imports["stdout"]) == [{"module": "fixture", "name": "increment", "kind": "function"}]
    wat = run(root, ["wasm-tools", "print", "unit.wasm"])
    assert "(func (param i32) (result i32))" in wat["stdout"]
    assert '(import "fixture" "increment"' in wat["stdout"]
    control = run(root, ["node", "harness.mjs"])
    assert control["stdout"].strip() == "42"
    worker_command = ["workerd", "test", "worker.capnp"]
    before = run(root, worker_command, 1)
    error = check_link(before)

    loader = root / "worker.mjs"
    original = loader.read_text()
    assert original.count("fixture: { next:") == 1
    corrected = original.replace("fixture: { next:", "fixture: { increment:")
    patch = root / "worker-import.patch"
    patch.write_text("".join(unified_diff(original.splitlines(keepends=True),
                                          corrected.splitlines(keepends=True),
                                          fromfile="worker.mjs", tofile="worker.mjs")))
    before_loader = digest(loader)
    repair = apply_repair(root, patch)
    after = run(root, worker_command)
    check_worker_success(after)
    assert digest(root / "unit.wasm") == EXPECTED_BINARY

    truncated = root / "truncated.wasm"
    truncated.write_bytes(bytes.fromhex("0061736d010000000101"))
    decode_tool = run(root, ["wasm-tools", "validate", "truncated.wasm"], 1)
    assert "unexpected end-of-file (at offset 0xa)" in decode_tool["stderr"]
    decode_node = run(root, ["node", "harness.mjs", "truncated.wasm"], 1)
    assert "CompileError:" in decode_node["stderr"]
    assert "LinkError:" not in decode_node["stderr"]
    return {
        "schema_version": 1,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "cwd": str(root),
        "host": {"platform": platform.platform(), "machine": platform.machine(),
                 "runtime": runtime, "python": platform.python_version()},
        "worker": {"compatibility_date": "2026-12-01", "compatibility_flags": [],
                   "runner": "local workerd test, no HTTP listener or deployment",
                   "package_version": "1.20261129.1"},
        "source": {"guide": "guides/diagnose.md", "uuid": DIAGNOSE_ID,
                   "source_ids": ["s1", "s2", "s5"], "wat": "examples/diagnose/core.wat",
                   "wat_sha256": digest(root / "core.wat")},
        "artifact": {"file": "unit.wasm", "format": "core WebAssembly v1",
                     "target": "wasm32 core, no WASI", "producer": "handwritten WAT assembled by wasm-tools",
                     "sha256": EXPECTED_BINARY, "size": (root / "unit.wasm").stat().st_size},
        "decode": {"phase": "decoding", "bytes_hex": truncated.read_bytes().hex(),
                   "sha256": digest(truncated), "validator": decode_tool, "node": decode_node},
        "link": {"phase": "linking", "exception": error, "original": before,
                 "loader_before_sha256": before_loader, "loader_after_sha256": digest(loader),
                 "repair": repair, "repair_patch_sha256": digest(patch), "repaired": after,
                 "control": control,
                 "falsifier": "If the same LinkError persists with a callable at fixture.increment "
                              "on the imports object actually passed to this instance, the field "
                              "name mismatch does not account for the failure."},
        "build": build, "validation": valid, "actual_imports": imports, "actual_wat": wat,
    }


def replay(root, receipt_path, patch):
    receipt = json.loads(receipt_path.read_text())
    assert receipt["schema_version"] == 1
    build = stage_worker(root)
    runtime = versions(root)
    for name, row in runtime.items():
        assert row["stdout"] == receipt["host"]["runtime"][name]["stdout"], name
    link = receipt["link"]
    assert digest(root / receipt["artifact"]["file"]) == receipt["artifact"]["sha256"]
    assert digest(root / "core.wat") == receipt["source"]["wat_sha256"]
    assert digest(root / "worker.mjs") == link["loader_before_sha256"]
    control = run(root, link["control"]["command"], link["control"]["exit"])
    assert control["stdout"] == link["control"]["stdout"]
    failed = run(root, link["original"]["command"], link["original"]["exit"])
    assert check_link(failed) == link["exception"]
    assert digest(patch) == link["repair_patch_sha256"]
    repair = apply_repair(root, patch)
    assert digest(root / "worker.mjs") == link["loader_after_sha256"]
    recovered = run(root, link["repaired"]["command"], link["repaired"]["exit"])
    check_worker_success(recovered)
    assert digest(root / receipt["artifact"]["file"]) == receipt["artifact"]["sha256"]
    return {"schema_version": 1, "cwd": str(root),
            "receipt_sha256": digest(receipt_path), "artifact_sha256": EXPECTED_BINARY,
            "host": receipt["host"], "worker": receipt["worker"], "build": build,
            "failure": failed, "repair": repair, "success": recovered, "control": control}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scratch", type=Path, help="A new directory in private scratch")
    parser.add_argument("--replay", nargs=2, type=Path, metavar=("RECEIPT", "PATCH"))
    args = parser.parse_args()
    root = args.scratch.resolve()
    receipt = replay(root, *args.replay) if args.replay else run_diagnosis(root)
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
