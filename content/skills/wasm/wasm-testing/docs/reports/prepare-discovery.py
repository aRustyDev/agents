"""Stage the pinned Rust module and neutral Wrangler project inputs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil

WORKSPACE = Path(__file__).resolve().parents[6]
SOURCE = WORKSPACE / "content/skills/wasm/wasm-testing/assets/examples"
DATE = "2026-12-01"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def stage(root, mode):
    root.mkdir(parents=True)
    library = SOURCE / "rust-module"
    files = {
        "generated/arithmetic.js": library / "generated/arithmetic.js",
        "generated/arithmetic_bg.wasm": library / "generated/arithmetic_bg.wasm",
        "module.wasm": SOURCE / "rust-worker/build/index_bg.wasm",
        "package.json": library / "package.json",
        "package-lock.json": library / "package-lock.json",
    }
    if mode == "positive":
        files["src/index.ts"] = library / "src/index.ts"
        for name in ("package.json", "package-lock.json"):
            files[f"previous/{name}"] = SOURCE / "worker-compat" / name
    for name, source in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, path)

    config = {"name": "arithmetic", "main": "src/index.ts" if mode == "positive" else "worker.ts",
              "compatibility_date": DATE, "compatibility_flags": []}
    (root / "wrangler.json").write_text(json.dumps(config, indent=2) + "\n")
    if mode == "positive":
        shutil.copyfile(root / "wrangler.json", root / "previous.json")
    else:
        source = (SOURCE / "worker-compat/mismatch.ts").read_text().replace(
            "./incompatible.wasm", "./module.wasm")
        (root / "worker.ts").write_text(source)
    return {p.relative_to(root).as_posix(): digest(p) for p in sorted(root.rglob("*")) if p.is_file()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("positive", "nearby"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(stage(args.output.resolve(), args.mode), indent=2))


if __name__ == "__main__":
    main()
