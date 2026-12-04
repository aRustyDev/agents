"""Build the reviewed arithmetic fixture and write the digest record consumed by CI attestation."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tomllib
from tempfile import TemporaryDirectory

ARCHIVE = "wasm-bindgen-0.2.130-aarch64-apple-darwin.tar.gz"
ARCHIVE_SHA = "b90ddb9357f584b1af897d58ad77e4cce2b48fc17e2a967bc249a87f72809444"
UPSTREAM = "https://github.com/wasm-bindgen/wasm-bindgen/releases/download/0.2.130/" + ARCHIVE
SOURCE_FILES = ("Cargo.lock", "Cargo.toml", "rust-toolchain.toml", "src/lib.rs", "index.js")
OUTPUTS = ("index.js", "arithmetic.js", "arithmetic_bg.wasm")


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def build(source, archive, output, revision):
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("expected a full Git revision")
    if fingerprint(archive) != ARCHIVE_SHA:
        raise ValueError("substituted wasm-bindgen archive")
    with TemporaryDirectory() as tmp:
        clean = Path(tmp)
        crate = clean / "crate"
        for name in SOURCE_FILES:
            dest = crate / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, dest)
        materials = {name: fingerprint(crate / name) for name in SOURCE_FILES}
        materials[UPSTREAM] = ARCHIVE_SHA
        # Extract only the named executable from the hash-pinned release.
        with tarfile.open(archive, "r:gz") as tar:
            member = tar.getmember(ARCHIVE[:-7] + "/wasm-bindgen")
            if not member.isfile():
                raise ValueError("expected a regular wasm-bindgen executable")
            binary = clean / "wasm-bindgen"
            with tar.extractfile(member) as src, binary.open("xb") as dest:
                shutil.copyfileobj(src, dest)
        binary.chmod(0o700)
        cargo = ["rustup", "run", "1.100.1", "cargo"]
        subprocess.run([*cargo, "fetch", "--locked"], cwd=crate, check=True)
        cache = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo")) / "registry/cache"
        for package in tomllib.loads((crate / "Cargo.lock").read_text())["package"]:
            if "source" not in package:
                continue
            if package["source"] != "registry+https://github.com/rust-lang/crates.io-index":
                raise ValueError("unexpected Cargo registry")
            name, version = package["name"], package["version"]
            archives = list(cache.glob(f"index.crates.io-*/{name}-{version}.crate"))
            if len(archives) != 1 or fingerprint(archives[0]) != package["checksum"]:
                raise ValueError(f"missing or substituted crate archive: {name}@{version}")
            materials[f"pkg:cargo/{name}@{version}"] = package["checksum"]
        target = clean / "target"
        rustc = subprocess.check_output(["rustup", "which", "--toolchain", "1.100.1", "rustc"], text=True).strip()
        subprocess.run([*cargo, "build", "--frozen", "--release", "--target", "wasm32-unknown-unknown",
                        "--target-dir", str(target)], cwd=crate, env={**os.environ, "RUSTC": rustc}, check=True)
        output.mkdir(parents=True, exist_ok=False)
        modules = output / "modules"
        subprocess.run([binary, "--target", "web", "--out-dir", modules, "--out-name", "arithmetic",
                        target / "wasm32-unknown-unknown/release/workers_rust_module.wasm"], check=True)
        shutil.copyfile(crate / "index.js", modules / "index.js")
        for path in modules.glob("*.d.ts"):
            path.unlink()
        if {p.name for p in modules.iterdir()} != set(OUTPUTS):
            raise ValueError("unexpected output inventory")
        record = {"format": "wasm-engineering/ci-build/v1", "revision": revision, "materials": materials,
                  "modules": {name: fingerprint(modules / name) for name in OUTPUTS}}
        (output / "build-record.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    _, src, upstream_archive, dest, commit = sys.argv
    build(Path(src), Path(upstream_archive), Path(dest).resolve(), commit)
