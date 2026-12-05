"""Measure the JavaScript log scan and the raw and optimized Rust/Wasm port."""
from http.client import HTTPConnection
import json
from math import ceil
from pathlib import Path
import re
import shutil
import socket
from statistics import median
from time import perf_counter

from examples import check
from sources import read_json, write_json
from worker_scenarios import EXAMPLES, common, inventory, local_worker, require, wrangler

NAME = "worker-hot-path"
VARIANTS = ("js", "raw", "optimized")
TRIALS = 3
WARMUP = 5
MEASURED = 24
OPT_FLAGS = ("-O3", "--all-features", "-g")


def batch(rows):
    lines = [f"{'WARN' if index % 4 == 0 else 'INFO'} {index} café 東京 status=ready"
             for index in range(rows)]
    # The final record deliberately has no trailing newline.
    return "\n".join(lines).encode(), (rows + 3) // 4


def post(connection, payload, matches):
    connection.request("POST", "/", payload)
    response = connection.getresponse()
    body = response.read()
    require(response.status == 200, f"hot path returned HTTP {response.status}: {body!r}")
    require(json.loads(body) == {"matches": matches, "bytes": len(payload)},
            f"hot-path output differs from the reference: {body!r}")


def timed_request(connection, payload, matches):
    start = perf_counter()
    post(connection, payload, matches)
    return (perf_counter() - start) * 1000


def trial(binary, directory, config, env, log, payload, matches):
    start = perf_counter()
    with local_worker(binary, directory, env, log, "--config", str(config), "--inspector-port", "0",
                      ready=None) as port:
        startup = (perf_counter() - start) * 1000
        connection = HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            first = timed_request(connection, payload, matches)
            for _ in range(WARMUP):
                post(connection, payload, matches)
            warm = [timed_request(connection, payload, matches) for _ in range(MEASURED)]
            post(connection, b"", 0)
            post(connection, b"WARNING misleading\nwarn lower case\nWARN final", 1)
        finally:
            connection.close()
    return {"readiness_ms": startup, "first_request_ms": first, "warm_ms": warm}


def bundle_sizes(binary, directory, config, output, env):
    check([binary, "deploy", "--config", str(config), "--dry-run", "--outdir", str(output)],
          directory, env)
    files = {path.relative_to(output).as_posix(): path.stat().st_size
             for path in sorted(output.rglob("*")) if path.suffix in {".js", ".mjs", ".wasm"}}
    require(any(name.endswith((".js", ".mjs")) for name in files),
            f"{config.name}: dry run produced no JavaScript entrypoint")
    return {"files": files, "total_bytes": sum(files.values())}


def wasm_contract(path, wasm_tools, env):
    check([wasm_tools, "validate", str(path)], path.parent, env)
    listing = check([wasm_tools, "objdump", str(path)], path.parent, env)
    return {**inventory(path, env), "bytes": path.stat().st_size,
            "custom_sections": re.findall(r'custom "([^"]+)"', listing)}


def capture_profile(binary, directory, config, scratch, env, payload, expected, output):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        inspector = sock.getsockname()[1]
    input_path = scratch / "profile-input.txt"
    input_path.write_bytes(payload)
    with local_worker(binary, directory, env, scratch / "profile.log", "--config", str(config),
                      "--inspector-port", str(inspector)) as port:
        return json.loads(check(["node", "profile.mjs", str(inspector), str(port), str(input_path),
                                 str(expected), str(output)], directory, env))


def summarize(trials):
    warm = sorted(duration for run in trials for duration in run["warm_ms"])
    return {"first_request_median_ms": median(run["first_request_ms"] for run in trials),
            "warm_p50_ms": median(warm), "warm_p95_ms": warm[ceil(len(warm) * .95) - 1],
            "warm_requests_per_second": len(warm) * 1000 / sum(warm)}


def decisions(results, sizes):
    # Example workload budgets, applied to the end-to-end HTTP measurements.
    baseline = {name: result["js"]["summary"]["warm_p95_ms"] for name, result in results.items()}
    return {variant: {
        "max_extra_bundle_bytes": 8192,
        "extra_bundle_bytes": sizes[variant]["total_bytes"] - sizes["js"]["total_bytes"],
        "large_p95_ratio_to_js_max": .9, "small_p95_ratio_to_js_max": 1.2,
        "large_p95_ratio_to_js": results["large"][variant]["summary"]["warm_p95_ms"] / baseline["large"],
        "small_p95_ratio_to_js": results["small"][variant]["summary"]["warm_p95_ms"] / baseline["small"],
    } for variant in ("raw", "optimized")}


def benchmark(scratch, env, install, wasm_tools, wasm_opt, profile_path):
    directory = EXAMPLES / NAME
    binary = wrangler("benchmark", env, install)
    cargo_env = dict(env, CARGO_TARGET_DIR=str(directory / "target"))
    check(["cargo", "build", "--locked", "--release", "--target", "wasm32-unknown-unknown"],
          directory, cargo_env)
    build = directory / "build"
    build.mkdir(exist_ok=True)
    raw, optimized = build / "raw.wasm", build / "optimized.wasm"
    shutil.copyfile(directory / "target/wasm32-unknown-unknown/release/worker_hot_path.wasm", raw)
    check([wasm_opt, *OPT_FLAGS, str(raw), "-o", str(optimized)], directory, env)
    contracts = {key: wasm_contract(path, wasm_tools, env)
                 for key, path in (("raw", raw), ("optimized", optimized))}
    for field in ("imports", "exports"):
        require(contracts["raw"][field] == contracts["optimized"][field],
                f"optimizer changed the tested module's {field}")
    require("name" in contracts["optimized"]["custom_sections"],
            "optimized build lost the name section")

    configs = {}
    for variant in VARIANTS:
        config = read_json(directory / "wrangler.jsonc")
        config["main"] = str(directory / f"worker-{variant}.ts")
        configs[variant] = scratch / f"{variant}.json"
        write_json(configs[variant], config)
    sizes = {variant: bundle_sizes(binary, directory, config, scratch / f"bundle-{variant}", env)
             for variant, config in configs.items()}
    for variant in ("raw", "optimized"):
        require(contracts[variant]["bytes"] in
                [size for name, size in sizes[variant]["files"].items() if name.endswith(".wasm")],
                f"{variant}: Wasm file missing from package")

    large, large_count = batch(4097)
    profile = capture_profile(binary, directory, configs["js"], scratch, env, large, large_count,
                              profile_path)
    results = {}
    for label, payload, expected in (("small", *batch(16)), ("large", large, large_count)):
        runs = {variant: [] for variant in VARIANTS}
        for index in range(TRIALS):
            for variant in VARIANTS[index:] + VARIANTS[:index]:
                log = scratch / f"{label}-{variant}-{index}.log"
                runs[variant].append(trial(binary, directory, configs[variant], env, log, payload, expected))
        results[label] = {"input_bytes": len(payload), "expected_matches": expected,
                          **{key: {"trials": data, "summary": summarize(data)} for key, data in runs.items()}}

    verdicts = decisions(results, sizes)
    for result in verdicts.values():
        result["meets_budget"] = (
            result["extra_bundle_bytes"] <= result["max_extra_bundle_bytes"]
            and result["large_p95_ratio_to_js"] <= result["large_p95_ratio_to_js_max"]
            and result["small_p95_ratio_to_js"] <= result["small_p95_ratio_to_js_max"]
        )
    info = common(NAME, binary, env, "TypeScript baseline and Rust core Wasm port")
    return {**info, "profiler": {**profile, "file": profile_path.name},
            "wasm_tools": check([wasm_tools, "--version"], directory, env),
            "binaryen": check([wasm_opt, "--version"], directory, env),
            "optimization_flags": OPT_FLAGS, "wasm_before_after": contracts, "packages": sizes,
            "trials_per_variant": TRIALS, "warmup_per_trial": WARMUP,
            "warm_samples_per_trial": MEASURED, "results": results, "budget": verdicts}
