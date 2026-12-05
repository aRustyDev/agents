#!/usr/bin/env python3
"""Measure a fixed JavaScript/Wasm workload under local Wrangler."""

import argparse
from datetime import datetime
import http.client
import json
import os
from pathlib import Path
import platform
import re
import signal
import statistics
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
VARIANTS = ("js", "raw", "optimized")
READY = re.compile(r"Ready on http://127\.0\.0\.1:(\d+)")
WRANGLER = ROOT / "node_modules/.bin/wrangler"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def start_options(variant):
    return [str(WRANGLER), "dev", f"worker-{variant}.mjs", "--local", "--ip", "127.0.0.1",
            "--port", "0", "--inspector-port", "0"]


def wait_ready(process, log):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and process.poll() is None:
        ready = READY.search(log.read_text(encoding="utf-8", errors="replace"))
        if ready:
            return int(ready[1])
        time.sleep(0.01)
    raise RuntimeError(f"Wrangler was not ready within 20 seconds\n{log.read_text(errors='replace')[-4000:]}")


def stop(process):
    if process.poll() is not None:
        return
    os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=5)


def get(connection, expected):
    connection.request("GET", "/")
    response = connection.getresponse()
    body = response.read()
    if (response.status, body) != (200, expected):
        raise RuntimeError(f"Expected HTTP 200 with {expected!r}, got {response.status} with {body[:300]!r}")


def run_trial(variant, expected, warmup, requests):
    with tempfile.TemporaryDirectory(prefix="wasm-engineering-benchmark-") as temporary:
        log = Path(temporary) / "wrangler.log"
        env = {**os.environ, "CLOUDFLARE_SEND_METRICS": "false", "WRANGLER_LOG_PATH": str(Path(temporary) / "debug.log")}
        started = time.perf_counter()
        with log.open("w", encoding="utf-8") as output:
            process = subprocess.Popen(start_options(variant), cwd=ROOT, env=env, stdout=output,
                                       stderr=subprocess.STDOUT, start_new_session=True)
        try:
            port = wait_ready(process, log)
            ready = time.perf_counter()
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                get(connection, expected)
                first_request = time.perf_counter() - ready
                for _ in range(warmup):
                    get(connection, expected)
                warm_started = time.perf_counter()
                for _ in range(requests):
                    get(connection, expected)
                warm_elapsed = time.perf_counter() - warm_started
            finally:
                connection.close()
        finally:
            stop(process)
    return {"startup_to_ready_ms": (ready - started) * 1000, "first_request_ms": first_request * 1000,
            "warm_requests_per_second": requests / warm_elapsed}


def build_artifacts(wasm_tools, wasm_opt):
    BUILD.mkdir(exist_ok=True)
    raw = BUILD / "raw.wasm"
    optimized = BUILD / "optimized.wasm"
    subprocess.run([wasm_tools, "strip", "--all", "checksum.wat", "-o", raw], cwd=ROOT, check=True)
    subprocess.run([wasm_opt, "-O3", raw, "-o", optimized], cwd=ROOT, check=True)
    for path in (raw, optimized):
        subprocess.run([wasm_tools, "validate", path], cwd=ROOT, check=True)
    return {path.stem: path.stat().st_size for path in (raw, optimized)}


def bundle_sizes():
    sizes = {}
    with tempfile.TemporaryDirectory(prefix="bundles-", dir=BUILD) as temporary:
        log = Path(temporary) / "wrangler.log"
        env = {**os.environ, "CLOUDFLARE_SEND_METRICS": "false", "WRANGLER_LOG_PATH": str(log)}
        for variant in VARIANTS:
            output = Path(temporary) / variant
            subprocess.run([WRANGLER, "deploy", f"worker-{variant}.mjs", "--dry-run", "--outdir", output],
                           cwd=ROOT, env=env, stdout=sys.stderr, check=True)
            modules = [file for file in output.iterdir() if file.suffix in (".js", ".mjs", ".wasm")]
            sizes[variant] = sum(file.stat().st_size for file in modules)
    return sizes


def version(command):
    return subprocess.check_output([command, "--version"], text=True).strip()


def positive_int(value):
    result = int(value)
    if result < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wasm-tools", default="wasm-tools")
    parser.add_argument("--wasm-opt", default="wasm-opt")
    parser.add_argument("--trials", type=positive_int, default=3)
    parser.add_argument("--warmup", type=positive_int, default=10)
    parser.add_argument("--requests", type=positive_int, default=100)
    parser.add_argument("--output", type=Path, help="Write the JSON receipt to this path")
    args = parser.parse_args()
    if not WRANGLER.is_file():
        parser.error("install Wrangler with npm ci first")

    artifact_bytes = build_artifacts(args.wasm_tools, args.wasm_opt)
    bundle_bytes = bundle_sizes()
    workload = read_json(ROOT / "workload.json")
    expected = str(workload["expected"]).encode("ascii")
    trials = {variant: [] for variant in VARIANTS}
    for index in range(args.trials):
        order = VARIANTS[index % len(VARIANTS):] + VARIANTS[:index % len(VARIANTS)]
        for variant in order:
            trials[variant].append(run_trial(variant, expected, args.warmup, args.requests))

    config = read_json(ROOT / "wrangler.jsonc")
    receipt = {
        "schema_version": 1,
        "tested_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "host": {"runtime": "local workerd", "platform": platform.platform(), "architecture": platform.machine()},
        "toolchain": {
            "node": version("node"),
            "python": platform.python_version(),
            "wrangler": read_json(ROOT / "node_modules/wrangler/package.json")["version"],
            "workerd": read_json(ROOT / "node_modules/workerd/package.json")["version"],
            "wasm_tools": version(args.wasm_tools),
            "wasm_opt": version(args.wasm_opt),
        },
        "worker": {"compatibility_date": config["compatibility_date"], "compatibility_flags": config.get("compatibility_flags", [])},
        "target": "WebAssembly core module, i32 arithmetic, no host imports",
        "workload": workload,
        "artifact_bytes": artifact_bytes,
        "emitted_bundle_bytes": bundle_bytes,
        "optimizer_flags": ["-O3"],
        "http_smoke": {"status": 200, "body": expected.decode("ascii")},
        "trial_count": args.trials,
        "warmup_requests_per_trial": args.warmup,
        "measured_requests_per_trial": args.requests,
        "trials": trials,
        "medians": {variant: {key: statistics.median(row[key] for row in rows) for key in rows[0]}
                    for variant, rows in trials.items()},
    }
    result = json.dumps(receipt, indent=2) + "\n"
    if args.output:
        args.output.write_text(result, encoding="utf-8")
    else:
        print(result, end="")


if __name__ == "__main__":
    main()
