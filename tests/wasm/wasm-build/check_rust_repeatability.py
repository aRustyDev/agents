#!/usr/bin/env python3
"""Build the pinned Rust Worker fixture twice and compare its Wrangler output."""

import argparse
import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path


FIXTURE = Path(__file__).resolve().parents[3] / "content/skills/wasm-engineering/examples/rust-module"
RUST_VERSION = "1.100.1"
TARGET = "wasm32-unknown-unknown"
SOURCE_FILES = (
    "Cargo.toml", "Cargo.lock", "package.json", "package-lock.json",
    "rust-toolchain.toml", "wrangler.jsonc",
)
COMPILER_WASM = f"target/{TARGET}/release/workers_rust_module.wasm"
TIMESTAMP = re.compile(
    rb"(?<=generated at )\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z(?=\.(?:\r?\n)?\Z)"
)
FIXED_TIMESTAMP = b"1970-01-01T00:00:00.000Z"


def run(argv, env, cwd, commands):
    result = subprocess.run(
        argv, env=env, cwd=cwd, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, check=False,
    )
    commands.append({"argv": argv, "exit": result.returncode})
    if result.returncode:
        raise RuntimeError(f"{shlex.join(argv)} exited {result.returncode}\n{result.stdout.rstrip()}")
    return result.stdout.strip()


def configure(source, scratch, offline, receipt):
    env = os.environ.copy()
    env.setdefault("CARGO_HOME", str(scratch / "cargo"))
    env.setdefault("npm_config_cache", str(scratch / "npm-cache"))
    env["WRANGLER_SEND_METRICS"] = "false"
    if offline:
        env.update(CARGO_NET_OFFLINE="true", npm_config_offline="true")

    pin = tomllib.loads((source / "rust-toolchain.toml").read_text())["toolchain"]
    if pin["channel"] != RUST_VERSION or TARGET not in pin["targets"]:
        raise RuntimeError(f"Expected the fixture to pin Rust {RUST_VERSION} with {TARGET}")
    packages = tomllib.loads((source / "Cargo.lock").read_text())["package"]
    bindgen_versions = {item["version"] for item in packages if item["name"] == "wasm-bindgen"}
    lock = json.loads((source / "package-lock.json").read_text())["packages"]
    config = json.loads((source / "wrangler.jsonc").read_text())
    receipt["workers"] = {
        "compatibility_date": config["compatibility_date"],
        "compatibility_flags": config.get("compatibility_flags", []),
    }

    commands = receipt["setup_commands"]
    rustc = Path(run(["rustup", "which", "--toolchain", RUST_VERSION, "rustc"], env, scratch, commands))
    env["PATH"] = os.pathsep.join((str(rustc.parent), env["PATH"]))
    env["RUSTC"] = str(rustc)
    rust = run([str(rustc), "--version", "--verbose"], env, scratch, commands)
    cargo = run(["cargo", "--version"], env, scratch, commands)
    targets = run(["rustup", "target", "list", "--installed", "--toolchain", RUST_VERSION],
                  env, scratch, commands)
    if f"release: {RUST_VERSION}" not in rust.splitlines() or cargo.split()[1] != RUST_VERSION:
        raise RuntimeError(f"Expected Rust and Cargo {RUST_VERSION}")
    if TARGET not in targets.splitlines():
        raise RuntimeError(f"Install the {TARGET} target for Rust {RUST_VERSION}")
    bindgen = run(["wasm-bindgen", "--version"], env, scratch, commands)
    if bindgen_versions != {bindgen.split()[1]}:
        raise RuntimeError(f"wasm-bindgen CLI {bindgen} must match Cargo.lock {sorted(bindgen_versions)}")
    receipt["versions"] = {
        "rustc": rust,
        "cargo": cargo,
        "wasm_bindgen": bindgen,
        "node": run(["node", "--version"], env, scratch, commands),
        "npm": run(["npm", "--version"], env, scratch, commands),
        "wrangler": lock["node_modules/wrangler"]["version"],
        "workerd": lock["node_modules/workerd"]["version"],
    }
    return env


def build(source, project, env, record, wrangler):
    shutil.copytree(source, project)
    env = dict(env, CARGO_TARGET_DIR=str(project / "target"),
               WRANGLER_LOG_PATH=str(project / "wrangler-logs"),
               npm_config_logs_dir=str(project / "npm-logs"))
    commands = record["commands"]
    run(["npm", "ci", "--no-audit", "--no-fund"], env, project, commands)
    installed = json.loads((project / "node_modules/wrangler/package.json").read_text())
    if installed["version"] != wrangler:
        raise RuntimeError(f"Expected Wrangler {wrangler}, found {installed['version']}")
    run(["npm", "exec", "--", "wrangler", "deploy", "--dry-run", "--outdir", "dist"],
        env, project, commands)

    artifacts = [project / COMPILER_WASM]
    for directory in ("generated", "dist"):
        artifacts.extend(path for path in (project / directory).rglob("*") if path.is_file())
    record["raw_artifacts"] = manifest({path.relative_to(project).as_posix(): path.read_bytes()
                                        for path in sorted(artifacts)})

    generated_wasm = (project / "generated/arithmetic_bg.wasm").read_bytes()
    sidecars = list((project / "dist").glob("*-arithmetic_bg.wasm"))
    if len(sidecars) != 1 or sidecars[0].read_bytes() != generated_wasm:
        raise RuntimeError("Wrangler must include the generated arithmetic Wasm bytes")
    for required in ("generated/arithmetic.js", "dist/index.js"):
        if required not in record["raw_artifacts"]:
            raise RuntimeError(f"Missing build artifact {required}")


def manifest(files):
    return {path: {"bytes": len(contents), "sha256": hashlib.sha256(contents).hexdigest()}
            for path, contents in sorted(files.items())}


def normalized_dist(directory):
    files, directories = {}, set()
    for path in directory.rglob("*"):
        relative = path.relative_to(directory).as_posix()
        if path.is_dir():
            directories.add(relative)
        else:
            files[relative] = path.read_bytes()

    readme = files.get("README.md", b"")
    value, count = TIMESTAMP.subn(FIXED_TIMESTAMP, readme)
    if count != 1:
        raise RuntimeError(f"Expected exactly one Wrangler generation timestamp in {directory / 'README.md'}")
    files["README.md"] = value
    return files, directories


def compare(first, second):
    first_files, first_directories = normalized_dist(first)
    second_files, second_directories = normalized_dist(second)
    differences = sorted(path for path in first_files.keys() | second_files.keys()
                         if first_files.get(path) != second_files.get(path))
    directory_differences = sorted(first_directories ^ second_directories)
    return {
        "path": "dist/README.md",
        "replacement_timestamp_utc": FIXED_TIMESTAMP.decode(),
        "first_dist_artifacts": manifest(first_files),
        "second_dist_artifacts": manifest(second_files),
        "differing_files": differences,
        "differing_directories": directory_differences,
        "matches": not (differences or directory_differences),
    }


def check_readme_negative_control(first, second, control):
    shutil.copytree(second, control)
    readme = control / "README.md"
    prefix = b"QA negative control.\n"
    modified = prefix + readme.read_bytes()
    readme.write_bytes(modified)

    comparison = compare(first, control)
    return {
        "path": comparison["path"],
        "added_prefix": prefix.decode(),
        "modified_raw_sha256": hashlib.sha256(modified).hexdigest(),
        "modified_normalized_sha256": comparison["second_dist_artifacts"]["README.md"]["sha256"],
        "comparison_matches": comparison["matches"],
        "differing_files": comparison["differing_files"],
        "differing_directories": comparison["differing_directories"],
        "passed": (
            not comparison["matches"]
            and comparison["differing_files"] == ["README.md"]
            and not comparison["differing_directories"]
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Use cached Cargo and npm packages")
    args = parser.parse_args()
    receipt = {
        "fixture": "wasm-engineering/examples/rust-module",
        "host": {"system": platform.system(), "release": platform.mac_ver()[0] or platform.release(),
                 "machine": platform.machine()},
        "target": TARGET,
        "binary_format": "WebAssembly core module",
        "offline": args.offline,
        "setup_commands": [],
        "builds": {},
    }
    try:
        with tempfile.TemporaryDirectory(prefix="wasm-rust-repeat-") as temporary:
            scratch = Path(temporary)
            source = scratch / "source"
            source.mkdir()
            for name in SOURCE_FILES:
                shutil.copyfile(FIXTURE / name, source / name)
            shutil.copytree(FIXTURE / "src", source / "src")
            receipt["source_files"] = manifest({path.relative_to(source).as_posix(): path.read_bytes()
                                                for path in source.rglob("*") if path.is_file()})
            env = configure(source, scratch, args.offline, receipt)
            for name in ("first", "second"):
                print(f"Building Rust fixture in {name} clean directory", file=sys.stderr)
                record = {"commands": []}
                receipt["builds"][name] = record
                build(source, scratch / name, env, record, receipt["versions"]["wrangler"])
            first_dist = scratch / "first/dist"
            second_dist = scratch / "second/dist"
            receipt["normalized"] = compare(first_dist, second_dist)
            if not receipt["normalized"]["matches"]:
                raise RuntimeError("Wrangler output differs after normalizing the README timestamp")
            receipt["negative_control"] = check_readme_negative_control(
                first_dist, second_dist, scratch / "negative-control/dist"
            )
            if not receipt["negative_control"]["passed"]:
                raise RuntimeError("The README negative control must be rejected as a README-only difference")
    except (OSError, RuntimeError, ValueError) as error:
        receipt["error"] = str(error)
        print(error, file=sys.stderr)
    print(json.dumps(receipt, indent=2))
    return int("error" in receipt)


if __name__ == "__main__":
    sys.exit(main())
