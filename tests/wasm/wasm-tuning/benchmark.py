#!/usr/bin/env python3
"""Exercise the shared Wrangler fixture and package raw tuning evidence."""

import argparse
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
from datetime import datetime
import zlib


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, record):
    path.write_text(json.dumps(record, indent=2) + "\n")


def summarize(values):
    center = statistics.median(values)
    return {
        "n": len(values),
        "median": center,
        "median_absolute_deviation": statistics.median(abs(value - center) for value in values),
        "range": [min(values), max(values)],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=lambda p: Path(p).resolve())
    parser.add_argument("output", type=lambda p: Path(p).resolve())
    parser.add_argument("--wasm-tools", default="wasm-tools")
    parser.add_argument("--wasm-opt", default="wasm-opt")
    args = parser.parse_args()
    fixture, output = args.fixture, args.output
    output.mkdir()
    here = Path(__file__).resolve().parent
    budget_path = here / "fixtures/benchmark-budget.json"
    control_path = here / "fixtures/wrong-control.wat"
    budget = json.loads(budget_path.read_text())
    gates = budget["gates"]
    args_list = [
        sys.executable, str(fixture / "benchmark.py"), "--wasm-tools", args.wasm_tools,
        "--wasm-opt", args.wasm_opt, "--trials", str(budget["trials"]),
        "--warmup", str(budget["warmup_requests_per_trial"]),
        "--requests", str(budget["warm_requests_per_trial"]),
        "--output", str(output / "fixture-run.json"),
    ]
    source_files = sorted(path for path in fixture.iterdir() if path.is_file() and path.name != "benchmark-receipt.json")
    inputs = {p.name: sha(p) for p in source_files}
    tool_commands = [args_list]
    print(args_list, flush=True)
    subprocess.run(args_list, cwd=fixture, check=True)
    run = json.loads((output / "fixture-run.json").read_text())
    assert run["http_smoke"] == {"status": budget["expected_status"], "body": budget["expected_body"]}
    assert run["workload"] == {"iterations": 1_000_000, "expected": int(budget["expected_body"])}

    spec = importlib.util.spec_from_file_location("shared_benchmark", fixture / "benchmark.py")
    shared = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(shared)
    wrong = fixture / "build/control.wasm"
    for cmd in ([args.wasm_tools, "strip", "--all", str(control_path), "-o", str(wrong)],
                [args.wasm_tools, "validate", str(wrong)]):
        tool_commands.append(cmd)
        print(cmd, flush=True)
        subprocess.run(cmd, cwd=fixture, check=True)
    (fixture / "worker-control.mjs").write_text(
        (fixture / "worker-raw.mjs").read_text().replace("./build/raw.wasm", "./build/control.wasm")
    )
    expected = budget["expected_body"].encode("ascii")
    try:
        shared.run_trial("control", expected, 1, 1)
    except RuntimeError as exc:
        diagnostic = str(exc)
        if "got 200 with b'0'" not in diagnostic:
            raise
    else:
        raise RuntimeError("The benchmark oracle accepted the incorrect control")
    control = [
        shared.run_trial("control", b"0", budget["warmup_requests_per_trial"], budget["warm_requests_per_trial"])
        for _ in range(budget["trials"])
    ]

    marks = {}
    packages = output / "bundles"
    for name in ("js", "raw", "optimized", "control"):
        dest = packages / name
        cmd = [str(shared.WRANGLER), "deploy", f"worker-{name}.mjs", "--dry-run", "--outdir", str(dest)]
        tool_commands.append(cmd)
        print(cmd, flush=True)
        env = dict(os.environ, CLOUDFLARE_SEND_METRICS="false", WRANGLER_LOG_PATH=str(output / "wrangler.log"))
        subprocess.run(cmd, cwd=fixture, env=env, check=True)
        files = sorted(p for p in dest.iterdir() if p.suffix in {".js", ".mjs", ".wasm"})
        entries = {
            p.name: {"sha256": sha(p), "bytes": p.stat().st_size,
                     "gzip_bytes": len(gzip.compress(p.read_bytes(), compresslevel=9, mtime=0))}
            for p in files
        }
        wasm = next((p for p in files if p.suffix == ".wasm"), None)
        if wasm is not None:
            assert sha(wasm) == sha(fixture / "build" / f"{name}.wasm")
        samples = control if name == "control" else run["trials"][name]
        summary = {metric: summarize([trial[metric] for trial in samples]) for metric in samples[0]}
        package_size = sum(entry["bytes"] for entry in entries.values())
        if name in run["emitted_bundle_bytes"]:
            assert package_size == run["emitted_bundle_bytes"][name]
        passes = {
            "correctness": name != "control",
            "raw_module_bytes": wasm is not None and wasm.stat().st_size <= gates["raw_module_bytes_max"],
            "emitted_js_and_wasm_bytes": package_size <= gates["emitted_js_and_wasm_bytes_max"],
            "median_warm_requests_per_second": (
                summary["warm_requests_per_second"]["median"] >= gates["median_warm_requests_per_second_min"]
            ),
        }
        marks[name] = {
            "module": None if wasm is None else f"bundles/{name}/{wasm.name}",
            "module_sha256": None if wasm is None else sha(wasm),
            "bundle_files": entries,
            "bundle_bytes": package_size,
            "sum_per_file_gzip_bytes": sum(entry["gzip_bytes"] for entry in entries.values()),
            "raw_trials": samples,
            "summary": summary,
            "passes": passes,
        }
    selected = next((name for name in ("raw", "optimized") if all(marks[name]["passes"].values())), None)
    assert marks["control"]["summary"]["warm_requests_per_second"]["median"] > max(
        marks[name]["summary"]["warm_requests_per_second"]["median"] for name in ("raw", "optimized")
    ), "control failed to demonstrate a faster but incorrect candidate"
    run.pop("trials")
    run.pop("medians")
    dump(output / "tuning-v1.json", {
        "schema_version": 1, "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "fixture": run,
        "fixture_input_sha256": inputs, "budget": budget, "budget_sha256": sha(budget_path),
        "wrong_control_source_sha256": sha(control_path), "wrong_control_oracle_diagnostic": diagnostic,
        "compression": {"method": "gzip per emitted JS or Wasm file, level 9, mtime 0",
                        "zlib": zlib.ZLIB_RUNTIME_VERSION, "scope": "diagnostic sum, excludes transport framing"},
        "timing": {
            "main_order": ["js,raw,optimized", "raw,optimized,js", "optimized,js,raw"] * 2,
            "control_order": "separate later cohort with identical workload, warmup and request count",
            "warm_repetitions": "throughput of each persistent serial batch, no per-request latency recorded",
            "uncertainty": "range and median absolute deviation across process trials, no production inference",
            "guest_cpu": "unmeasured",
        },
        "commands": tool_commands,
        "variants": marks,
        "build_handoff": {"baseline": "raw", "chosen": selected, "verdict": "accept" if selected else "reject"},
    })
    if not selected:
        sys.exit("No Wasm variant meets the declared gates")
    print(f"Selected {selected} for the local workload")


if __name__ == "__main__":
    main()
