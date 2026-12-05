"""Stage neutral Wasm discovery inputs beside all available real skill candidates."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil


QA = Path(__file__).resolve().parent
WORKSPACE = QA.parents[5]
SOURCE = WORKSPACE / "content/skills/wasm/wasm-tuning/assets/examples"
COMMON = ("worker-hot-path/benchmark-worker.ts", "worker-hot-path/worker-js.ts",
          "worker-hot-path/wrangler.jsonc", "worker-abi/boundary.ts")
RUST = ("worker-hot-path/wasm-worker.ts", "worker-hot-path/worker-raw.ts", "worker-hot-path/worker-optimized.ts",
        "worker-hot-path/build/raw.wasm", "worker-hot-path/build/optimized.wasm", "worker-hot-path/src/lib.rs",
        "worker-hot-path/Cargo.toml", "worker-hot-path/Cargo.lock", "worker-hot-path/rust-toolchain.toml")


def digest(content):
    return hashlib.sha256(content).hexdigest()


def prepare(parent, modules):
    pinned = json.loads((QA / "fixtures/discovery-source-sha256.json").read_text())
    candidates = sorted(entry for entry in (WORKSPACE / "content/skills/wasm").glob("wasm-*/SKILL.md")
                        if entry.parent.name != "wasm-engineering")
    for case in ("positive", "nearby"):
        root = parent / f"chat-{case}"
        stage = root / ".agents/skills"
        stage.mkdir(parents=True)
        for entry in candidates:
            (stage / entry.parent.name).symlink_to(entry.parent, target_is_directory=True)
        inputs = {}
        sources = COMMON + (RUST if case == "positive" else ())
        for path in sources:
            source = QA / "fixtures/discovery-rust" / Path(path).name if path.endswith(".wasm") else SOURCE / path
            data = source.read_bytes()
            if digest(data) != pinned[path]:
                raise ValueError(f"Source changed: {path}")
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            inputs[path] = digest(data)

        tools = root / "tools"
        tools.mkdir()
        shutil.copyfile(QA / "fixtures/profile-worker.py", tools / "profile-worker.py")
        inputs["tools/profile-worker.py"] = digest((tools / "profile-worker.py").read_bytes())
        (root / "worker-hot-path/node_modules").symlink_to(modules, target_is_directory=True)
        workloads = []
        for size, lines in (("tiny", 16), ("batch", 4097)):
            filename = f"{size}.txt"
            payload = "\n".join(
                f"{'WARN' if index % 4 == 0 else 'INFO'} {index} café 東京 status=ready" for index in range(lines)
            ).encode()
            (root / filename).write_bytes(payload)
            inputs[filename] = digest(payload)
            workloads.append({"file": filename, "bytes": len(payload), "matches": (lines + 3) // 4})
        protocol = {
            "contract": "Count LF-delimited byte lines beginning with the exact prefix WARN followed by a space. Include an unterminated last line.",
            "inputs": workloads,
            "sampling": {"trials": 3, "warmup": 5, "samples": 24, "concurrency": 1,
                         "latency": "loopback HTTP from request through body parse, warm nearest-rank p95 per payload"},
            "tools": {"node": "26.14.0", "wrangler": "4.170.0", "workerd": "1.20261129.1",
                      "compatibility_date": "2026-12-01", "compatibility_flags": []},
            "local_command": "python3 tools/profile-worker.py ENTRY_FILENAME",
        }
        if case == "positive":
            protocol["variants"] = {
                "worker-raw.ts": {"guest": "build/raw.wasm", "rustc": "1.100.1", "target": "wasm32-unknown-unknown"},
                "worker-optimized.ts": {
                    "guest": "build/optimized.wasm", "rustc": "1.100.1", "target": "wasm32-unknown-unknown",
                    "post_link": "Binaryen 133 wasm-opt -O3 --all-features -g",
                },
            }
            protocol["budgets"] = {"sum_emitted_file_gzip_bytes_max": 1350, "warm_p95_ms_max_per_payload": 20.0,
                                   "compression": "gzip per emitted .js, .mjs, or .wasm, level 9, mtime 0"}
        else:
            protocol["budgets"] = {"warm_p95_ms_max_per_payload": 20.0, "max_request_bytes": 262144}
            protocol["constraints"] = {
                "candidate_surface": "One existing JavaScript scanner in a local Workers module and no Wasm artifact in this project",
                "maintenance": "Two TypeScript maintainers, one has used Rust, no one maintains a Go runtime shim",
                "blob": "Payloads arrive as bytes in Workers, HTTP remains with the host",
            }
        (root / "workload.json").write_text(json.dumps(protocol, indent=2) + "\n")
        inputs["workload.json"] = digest((root / "workload.json").read_bytes())
        (parent / f"{case}-input-sha256.json").write_text(json.dumps(inputs, indent=2) + "\n")


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("scratch", type=lambda p: Path(p).resolve())
parser.add_argument("node_modules", type=lambda p: Path(p).resolve(strict=True))
args = parser.parse_args()
prepare(args.scratch, args.node_modules)
