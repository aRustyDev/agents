#!/usr/bin/env python3
"""Replay the fresh family's exact generated Worker with overlapping HTTP calls."""

import argparse
import json
from pathlib import Path
import re
import shutil

from verify_host import Evidence, bundle, exercise_add_requests, prepare, sha256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chat_project", type=Path)
    parser.add_argument("scratch", type=Path)
    parser.add_argument("compiler_shim", type=Path)
    parser.add_argument("--changed-path", default="/?b=24", help="Route for 19 + 24")
    args = parser.parse_args()
    source = args.chat_project.resolve(strict=True)
    root = args.scratch.resolve()
    root.mkdir()
    project = root / "consumer"
    prepare(project, source)
    for name in ("worker.ts", "build.sh", "main.go"):
        shutil.copyfile(source / name, project / name)
    (project / "build").mkdir()
    for name in ("main.wasm", "wasm_exec.js"):
        shutil.copyfile(source / "build" / name, project / "build" / name)
    assert sha256(project / "build/wasm_exec.js") == sha256(args.compiler_shim)
    entry = project / "worker.ts"
    assert "await go.run(instance)" in entry.read_text()
    assert re.search(r"add\(left, right\)", entry.read_text())
    evidence = Evidence(root)
    result = bundle(evidence, project, project / "build/main.wasm")
    result.update({"schema_version": 1, "source_chat_project": str(source),
                   "inputs": {name: sha256(project / name) for name in (
                       "main.go", "build.sh", "worker.ts", "package-lock.json",
                       "wrangler.jsonc", "build/wasm_exec.js")},
                   "state_lifetime": "New TinyGo runtime and Wasm instance per request",
                   "target": "wasm", "build_mode": "c-shared",
                   "requests": evidence.serve(project, "family", lambda base: exercise_add_requests(
                       base, args.changed_path)), "commands": evidence.commands})
    (root / "family-http.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
