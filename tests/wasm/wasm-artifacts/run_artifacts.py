"""Build the isolated fixtures and check the artifact handoff."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess

QA = Path(__file__).resolve().parent
SHARED = QA.parents[2] / "content/skills/wasm-engineering/examples/secondary-hosts/composition"
TOOLS_VERSION = "wasm-tools 1.264.0 (9929c14cf 2026-12-02)"
CONTRACT = {
    "imports": [],
    "export": {"name": "answer", "kind": "function", "params": ["i32"], "results": ["i32"]},
    "memory": {"source": "internal", "exported": False, "initial_pages": 1, "maximum_pages": 2},
    "start": {"kind": "core-start-section", "function_index": 0},
    "custom": {"name": "contract.fixture", "payload": "bytes-v1"},
    "input": 40,
    "output": 42,
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="unused scratch path")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir()
    wasm_tools = os.environ.get("WASM_TOOLS", "wasm-tools")
    commands = []

    def run(*argv, expected=0, diagnostic=None):
        argv = list(map(str, argv))
        result = subprocess.run(argv, cwd=out, capture_output=True, text=True)
        commands.append({"cwd": str(out), "argv": argv, "exit": result.returncode,
                         "stdout": result.stdout, "stderr": result.stderr})
        write_json(out / "commands.json", commands)
        if result.returncode != expected or (diagnostic and diagnostic not in result.stderr):
            raise RuntimeError(f"{argv} exited {result.returncode}: {result.stderr}")
        return result.stdout.strip()

    tools = run(wasm_tools, "--version")
    if tools != TOOLS_VERSION:
        raise RuntimeError(f"Expected {TOOLS_VERSION}, observed {tools}")
    node = run("node", "--version")
    entry = QA / "fixtures/entry.wat"
    world = SHARED / "world.wit"
    provider = SHARED / "provider.wat"
    run(wasm_tools, "parse", entry, "-o", "original.wasm")
    original_sha = digest(out / "original.wasm")
    run(wasm_tools, "strip", "--delete", "^name$", "original.wasm", "-o", "replacement.wasm")
    control_source = out / "control.wat"
    control_source.write_text(entry.read_text().replace('(export "answer")', '(export "other")'))
    run(wasm_tools, "parse", control_source, "-o", "control.wasm")
    run(wasm_tools, "component", "embed", world, "--world", "provider", provider,
        "-o", "provider.core.wasm")
    run(wasm_tools, "component", "new", "provider.core.wasm", "-o", "component.wasm")

    # Keep the complete type-section header and only one byte of its declared payload.
    original = (out / "original.wasm").read_bytes()
    assert original[8:11] == bytes([1, 9, 2])
    (out / "truncated.wasm").write_bytes(original[:11])

    records = {}
    for key, export in (("original", "answer"), ("replacement", "answer"), ("control", "other")):
        filename = f"{key}.wasm"
        data = (out / filename).read_bytes()
        assert data[:8] == bytes.fromhex("0061736d01000000")
        run(wasm_tools, "validate", "--features", "wasm1", filename)
        wat = run(wasm_tools, "print", filename)
        assert "(param" in wat and "(result i32)" in wat and f'(export "{export}" (func' in wat
        assert "  (import " not in wat and "  (start " in wat
        sections = run(wasm_tools, "objdump", filename).splitlines()
        records[key] = {
            "filename": filename, "sha256": digest(out / filename), "bytes": len(data),
            "format": "core-module", "target": "wasm32", "features_validated": "wasm1",
            "imports": [], "exports": [dict(CONTRACT["export"], name=export)],
            "memory": CONTRACT["memory"], "start": CONTRACT["start"], "validation_exit": 0,
            "sections": [line.split("|", 1)[0].strip() for line in sections],
            "wat": wat,
        }

    component = out / "component.wasm"
    assert component.read_bytes()[:8] == bytes.fromhex("0061736d0d000100")
    run(wasm_tools, "validate", "--features", "wasm1,component-model", component.name)
    wit = run(wasm_tools, "component", "wit", component.name)
    assert "export example:math/arithmetic@0.1.0;" in wit
    assert "double: func(input: s32) -> s32;" in wit and "  import " not in wit
    records["component"] = {
        "filename": component.name, "sha256": digest(component), "bytes": component.stat().st_size,
        "format": "component", "target": "wasm32 canonical ABI for the nested module",
        "features_validated": "wasm1,component-model", "validation_exit": 0,
        "imports": [], "exports": ["example:math/arithmetic@0.1.0#double(s32) -> s32"],
        "memory": [], "start": None, "wit": wit,
        "structure": run(wasm_tools, "print", component.name),
        "sections": run(wasm_tools, "objdump", component.name).splitlines(),
    }
    run(wasm_tools, "validate", "--features", "wasm1", "truncated.wasm", expected=1,
        diagnostic="unexpected end-of-file")
    records["truncated"] = {
        "filename": "truncated.wasm", "sha256": digest(out / "truncated.wasm"), "bytes": 11,
        "format": "malformed core module", "header": original[:8].hex(),
        "features_validated": "wasm1", "validation_exit": 1, "diagnostic": commands[-1]["stderr"],
    }
    replacement = (out / "replacement.wasm").read_bytes()
    assert original_sha == records["original"]["sha256"]
    assert original_sha != records["replacement"]["sha256"]
    assert original.startswith(replacement)
    assert records["original"]["sections"] == records["replacement"]["sections"] + ['custom "name"']
    assert 'custom "contract.fixture"' in records["replacement"]["sections"]

    inventory = {
        "schema_version": 1, "host": platform.platform(), "runtime": {"node": node},
        "assembler_and_transformer": tools,
        "sources": {str(p.relative_to(QA.parents[2])): digest(p) for p in (entry, world, provider)},
        "contract": CONTRACT,
        "artifacts": records,
        "transform": {"argv": ["strip", "--delete", "^name$"], "added_sections": [],
                      "removed_sections": ["name"], "retained_bytes_identical": True,
                      "interface_differences": []},
    }
    inventory_path = out / "inventory.json"
    write_json(inventory_path, inventory)
    handoff = {}
    for key, expected, diagnostic in (
        ("original", 0, None), ("replacement", 0, None),
        ("control", 1, "Required function export answer is missing"),
    ):
        record = records[key]
        result = run("node", QA / "consume.mjs", inventory_path, key, record["filename"],
                     record["sha256"], expected=expected, diagnostic=diagnostic)
        handoff[key] = {"sha256": record["sha256"], "exit": expected,
                        "result": json.loads(result) if result else None, "diagnostic": diagnostic}
    run("node", QA / "consume.mjs", inventory_path, "replacement", "replacement.wasm", original_sha,
        expected=1, diagnostic="Artifact digest mismatch")
    handoff["digest_control"] = {"exit": 1, "supplied_sha256": original_sha,
                                 "diagnostic": "Artifact digest mismatch"}
    write_json(out / "handoff.json", {"schema_version": 1,
                                     "inventory_sha256": digest(inventory_path), "cases": handoff})
    print(f"Verified Wasm inventory and handoff: {out}")


if __name__ == "__main__":
    main()
