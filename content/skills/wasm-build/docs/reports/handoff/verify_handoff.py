#!/usr/bin/env python3
"""Verify the TinyGo reactor handoff without loading its JavaScript or calling Wasm."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path


def file_record(root, relative):
    path = root / relative
    if not path.is_file():
        raise ValueError(f"missing required file: {relative}")
    if not path.resolve().is_relative_to(root):
        raise ValueError(f"file is outside the handoff: {relative}")
    with path.open("rb") as content:
        return {
            "path": relative,
            "bytes": path.stat().st_size,
            "sha256": hashlib.file_digest(content, "sha256").hexdigest(),
        }


def signature(declaration):
    return {
        key: [value for group in re.findall(rf"\({token} ([^()]+)\)", declaration)
              for value in group.split()]
        for key, token in (("params", "param"), ("results", "result"))
    }


def wasm_inventory(binary):
    subprocess.run(["wasm-tools", "validate", str(binary)], check=True)
    wat = subprocess.check_output(["wasm-tools", "print", "--skeleton", str(binary)], text=True)
    imports, exports, functions = [], [], {}
    for line in wat.splitlines():
        if line.startswith("  (import "):
            match = re.fullmatch(r'  \(import "([^"]+)" "([^"]+)" \(func (.+)\)\)', line)
            if match is None:
                raise ValueError(f"unexpected reactor import: {line}")
            module, name, declaration = match.groups()
            imports.append({"module": module, "name": name, "kind": "func",
                            **signature(declaration)})
        elif match := re.match(r"  \(func (?:(\$\S+) )?\(;(\d+);\)(.*)", line):
            symbol, index, declaration = match.groups()
            functions[index] = signature(declaration)
            if symbol:
                functions[symbol] = functions[index]
        elif match := re.fullmatch(r'  \(export "([^"]+)" \((\w+) (\S+)\)\)', line):
            exports.append(match.groups())

    return {
        "imports": imports,
        "exports": [
            {"name": name, "kind": kind, **(functions[ref] if kind == "func" else {})}
            for name, kind, ref in exports
        ],
    }


def verify(root):
    receipt = json.loads((root / "receipt.json").read_text())
    if receipt["schema_version"] != 1:
        raise ValueError("unsupported handoff version")
    expected_files = {entry["path"]: entry for entry in receipt["files"]}
    required = ("build/main.wasm", "build/wasm_exec.js", "worker.ts")
    for relative in required:
        if relative not in expected_files:
            raise ValueError(f"receipt omits required file: {relative}")
    for relative, expected in expected_files.items():
        if file_record(root, relative) != expected:
            raise ValueError(f"size or SHA-256 mismatch: {relative}")
    wasm_digest = expected_files["build/main.wasm"]["sha256"]
    sidecar = receipt["wrangler_wasm"]
    if expected_files.get(sidecar, {}).get("sha256") != wasm_digest:
        raise ValueError("Wrangler sidecar digest differs from the guest")
    inventory = wasm_inventory(root / "build/main.wasm")
    if inventory != receipt["inventory"]:
        raise ValueError("Wasm imports or exports differ from the receipt")
    by_name = {export["name"]: export for export in inventory["exports"]}
    for name, params, results in (("_initialize", [], []), ("add", ["i32", "i32"], ["i32"])):
        if by_name.get(name) != {"name": name, "kind": "func", "params": params, "results": results}:
            raise ValueError(f"wrong reactor signature: {name}")
    if "_start" in by_name:
        raise ValueError("reactor unexpectedly exports _start")
    print(f"PASS guest and Wrangler Wasm SHA-256 {wasm_digest}")
    print("PASS matching glue and all file digests")
    print("PASS typed imports, _initialize(), add(i32, i32) -> i32")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("handoff", type=Path)
    args = parser.parse_args()
    try:
        verify(args.handoff.resolve(strict=True))
    except (KeyError, OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"handoff preflight: {error}\n")


if __name__ == "__main__":
    main()
