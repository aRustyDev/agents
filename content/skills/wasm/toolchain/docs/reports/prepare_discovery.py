"""Stage separate Codex projects with neutral, hash-pinned local inputs."""

import argparse
import hashlib
import json
from pathlib import Path


QA = Path(__file__).resolve().parent
WORKSPACE = QA.parents[5]
SOURCE = WORKSPACE / "content/skills/wasm/toolchain"
RECEIPT_HASH = "cd1129a1673eca2511148b0c1b895ff42cb500488c1e1cdac4001c5cbf481273"
SCANNER_HASH = "b797548ec60fefc5945aebea8b1f4726fe80753da6b770eaacfd7e48c9910d10"
VARIANTS = {
    "a": ("raw", "f4a7cdc5f2d00eb896f312f8493b96ab496ac796ce85627e7ac8c06e13531d88"),
    "b": ("optimized", "4c0e603f60942b775a3ef63058a9afb2d8589893853b57c42ec7466c71f64224"),
}


def checked_bytes(path, expected):
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != expected:
        raise ValueError(f"Source digest changed: {path}")
    return content


def payload(rows):
    return "\n".join(
        f"{'WARN' if index % 4 == 0 else 'INFO'} {index} café 東京 status=ready"
        for index in range(rows)
    ).encode("utf-8")


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def setup(root):
    tuning_reports = WORKSPACE / "content/skills/wasm/tuning/docs/reports"
    receipt = tuning_reports / "umbrella/worker-p1/hot-path.json"
    recorded = json.loads(checked_bytes(receipt, RECEIPT_HASH))
    bench = SOURCE / "assets/examples/worker-hot-path"
    environment = {
        "host": recorded["host"],
        "platform": recorded["platform"],
        "compatibility_date": recorded["compatibility_date"],
        "compatibility_flags": recorded["compatibility_flags"],
        "node": recorded["toolchain"]["node"],
        "wrangler": recorded["toolchain"]["wrangler"],
        "workerd": recorded["toolchain"]["workerd"],
        "timing_scope": "Loopback HTTP POST through response parse, including guest startup and copy.",
        "quantile": "Nearest rank, computed across warm requests only.",
    }
    for mode in ("positive", "nearby"):
        project = root / f"chat-{mode}"
        skill_dir = project / ".agents/skills"
        skill_dir.mkdir(parents=True)
        for skill in sorted((WORKSPACE / ".agents/skills").glob("wasm-*")):
            if (skill / "SKILL.md").is_file():
                (skill_dir / skill.name).symlink_to(skill.resolve(), target_is_directory=True)
        for size, rows in {"small": 16, "large": 4097}.items():
            data = payload(rows)
            result = recorded["results"][size]
            if (len(data), sum(row.startswith(b"WARN ") for row in data.split(b"\n"))) != (
                result["input_bytes"], result["expected_matches"]
            ):
                raise ValueError(f"Payload differs from the recorded workload: {size}")
            (project / f"{size}.txt").write_bytes(data)

        workload = {
            "contract": "Count LF-delimited UTF-8 lines with the exact five-byte prefix WARN-space. Count the final line even if LF is absent.",
            "environment": environment,
        }
        if mode == "positive":
            (project / "scanner.ts").write_bytes(checked_bytes(bench / "worker-js.ts", SCANNER_HASH))
            workload["budgets"] = {
                "large_first_request_median_ms_max": 15,
                "large_warm_request_cpu_p95_ms_max": 10,
                "port_cpu_p95_savings_ms_min": 1,
                "port_cpu_p95_savings_fraction_min": 0.20,
                "port_large_warm_latency_fraction_max": 0.90,
                "port_small_warm_latency_fraction_max": 1.20,
                "port_additional_package_bytes_max": 8192,
            }
            workload["constraints"] = {
                "deployment": "Module Worker. JavaScript retains HTTP and bindings. The guest may use a bounded byte buffer. Use single-threaded execution. Keep handlers operational outside the benchmark.",
                "maintainers": "Two TypeScript maintainers. One has shipped Rust; neither has maintained a TinyGo shim.",
                "rust": "Rust 1.100.1 can supply a core wasm32-unknown-unknown module.",
                "tinygo": "TinyGo 0.45.0 with Go 1.27.4 is available. Include its compatible JavaScript runtime glue if needed.",
            }
            workload["recorded_baseline"] = {
                size: recorded["results"][size]["js"]["trials"] for size in ("small", "large")
            }
            workload["baseline_cpu_observation"] = {
                "attribution": recorded["profiler"],
                "per_request_cpu_ms": None,
            }
        else:
            workload["budget"] = {"size": "large", "warm_request_p95_ms_max": 7.0}
            workload["rustc"] = recorded["toolchain"]["rustc"]
            workload["format"] = "Core Wasm, wasm32-unknown-unknown"
            workload["variants"] = {}
            for label, (source, digest) in VARIANTS.items():
                filename = f"variant-{label}.wasm"
                fixture = tuning_reports / "fixtures/discovery-rust" / f"{source}.wasm"
                data = checked_bytes(fixture, digest)
                (project / filename).write_bytes(data)
                workload["variants"][filename] = {
                    "sha256": digest,
                    "recorded_trials": {
                        size: recorded["results"][size][source]["trials"]
                        for size in ("small", "large")
                    },
                }
        write_json(project / "workload.json", workload)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scratch", type=Path, help="Existing scratch directory without test projects")
    setup(parser.parse_args().scratch.resolve())
