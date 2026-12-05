"""Verify the existing publication and run the unchanged Indexer suite on a copy."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

WORKSPACE = Path(__file__).resolve().parents[3]
MICRO = WORKSPACE / "microservices"
REVISION = "929d4dd61a2fa7e9dd2526b3ef429e779cf20553"
MANIFEST_SHA256 = "5bc39a69f6adaedc9749f9d6db9f7554a60fad4b7eae081017ef5a73030036a9"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scratch", type=Path, help="Private directory for the copy, stage and logs")
    args = parser.parse_args()
    root = args.scratch.resolve()
    root.mkdir(parents=True, exist_ok=True)
    reports = root / "indexer-receipts"
    reports.mkdir()
    indexer, stage = root / "indexer", root / "microservice-seams"
    source = WORKSPACE / "wasm/qa/indexer"
    rows = []

    def run(check, command, cwd=root, data=None, env=None):
        result = subprocess.run(command, cwd=cwd, input=data, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (reports / f"{check}.log").write_text(result.stdout)
        row = {"check": check, "cwd": str(cwd), "command": command, "exit": result.returncode,
               "diagnostics": f"{check}.log"}
        if env:
            retained = ("UV_CACHE_DIR", "UV_OFFLINE", "PLAYWRIGHT_BROWSERS_PATH",
                        "TMPDIR", "PYTHONDONTWRITEBYTECODE")
            row["environment"] = {key: env[key] for key in retained if key in env}
        rows.append(row)
        (reports / "checks.json").write_text(json.dumps(rows, indent=2) + "\n")
        print(f"{check}: {result.returncode}", flush=True)
        return result.returncode

    if run("snapshot-copy", ["cp", "-R", str(source), str(indexer)]):
        return 1
    if run("manifest-pin", ["shasum", "-a", "256", "-c", "-"], indexer,
           data=f"{MANIFEST_SHA256}  SHA256SUMS\n"):
        return 1
    if run("snapshot-files", ["shasum", "-a", "256", "-c", "SHA256SUMS"], indexer):
        return 1
    (reports / "publication.json").write_text(json.dumps({
        "commit": REVISION, "manifest_sha256": MANIFEST_SHA256,
        "source": str(source), "reference_verification": "../indexer/receipts/relocated-layout/checks.json",
    }, indent=2) + "\n")
    if run("stage", [sys.executable, str(MICRO / "shared/stage_skill.py"),
                     "microservice-seams", str(stage)]):
        return 1
    guide = stage / "tests/indexer/test-guide.md"
    (reports / "test-guide.md").write_bytes(guide.read_bytes())
    mapping = json.loads((indexer / "fixtures.json").read_text())
    fixture = {name: str(indexer / path) for name, path in mapping.items()}
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env.setdefault("UV_CACHE_DIR", str(root / "uv-cache"))
    env.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(root / "browsers"))
    (root / "tmp").mkdir(exist_ok=True)
    env["TMPDIR"] = str(root / "tmp")
    exits = [
        run("indexer-regression", ["uv", "run", "regression.py", "check", fixture["v1"]],
            guide.parent, env=env),
        run("indexer-manifest", [sys.executable, str(MICRO / "shared/validate_bundle.py"), fixture["v1"]],
            env=env),
        run("architecture-handoff", [
            sys.executable, str(MICRO / "skills/microservice-architecture/tests/check_handoffs.py"),
            "--seams", fixture["v1"], "--legacy", fixture["legacy"], "--evaluate", fixture["evaluate"],
            "--refactor", fixture["refactor"], "--current-state", fixture["current"],
            "--greenfield", fixture["greenfield"], "--requirements", fixture["requirements"],
            "--sparse-evaluate", fixture["sparse"], "--plan", fixture["plan"],
        ], env=env),
        run("planning-handoff", [
            sys.executable, str(MICRO / "skills/microservice-planning/tests/check_handoff.py"),
            fixture["plan"], str(Path(fixture["refactor"]) / "index.md"),
        ], env=env),
    ]
    return int(any(exits))


if __name__ == "__main__":
    sys.exit(main())
