"""Record and verify the packaged Worker ABI example artifacts against a trusted manifest."""
import argparse
import os
from pathlib import Path

from layout import example
from sources import read_json, write_json
from worker_scenarios import common, digest, require, wrangler

FIXTURE = "worker-abi"
INPUTS = ("Cargo.lock", "package-lock.json", "rust-toolchain.toml", "wrangler.jsonc")


def input_hashes():
    return {name: digest(example(FIXTURE) / name) for name in INPUTS}


def artifact_hashes(bundle):
    files = sorted(path for path in bundle.rglob("*")
                   if path.is_file() and path.suffix in {".js", ".mjs", ".wasm"})
    require(any(path.suffix == ".wasm" for path in files), f"{bundle}: missing packaged Wasm")
    require(any(path.suffix in {".js", ".mjs"} for path in files), f"{bundle}: missing packaged loader")
    require(all(not path.is_symlink() and path.resolve().is_relative_to(bundle.resolve())
                for path in files), f"{bundle}: packaged assets must be regular files within this directory")
    return {path.relative_to(bundle).as_posix(): digest(path) for path in files}


def record(bundle, manifest, binary, env):
    data = {**common(FIXTURE, binary, env, "packaged Rust core Wasm and Worker JavaScript"),
            "schema": 1, "input_sha256": input_hashes(), "artifact_sha256": artifact_hashes(bundle)}
    write_json(manifest, data)
    return data


def verify(bundle, manifest):
    data = read_json(manifest)
    require(data.get("schema") == 1 and data.get("fixture") == FIXTURE, "unknown provenance manifest")
    for field, actual in (("input_sha256", input_hashes()), ("artifact_sha256", artifact_hashes(bundle))):
        expected = data[field]
        changed = sorted(key for key in actual.keys() | expected.keys()
                         if actual.get(key) != expected.get(key))
        require(not changed, f"{field} mismatch: {', '.join(changed)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("record", "verify"))
    parser.add_argument("bundle", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    try:
        if args.operation == "record":
            env = dict(os.environ)
            record(args.bundle, args.manifest, wrangler(FIXTURE, env, False), env)
        else:
            verify(args.bundle, args.manifest)
    except (RuntimeError, OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"provenance {args.operation}: passed")


if __name__ == "__main__":
    main()
