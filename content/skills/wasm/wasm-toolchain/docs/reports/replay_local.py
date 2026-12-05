"""Remeasure the pinned log scan packages on local workerd with the original oracle."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bench", type=Path, help="Scratch umbrella copy with its tools and fixtures")
    parser.add_argument("output", type=Path, help="New scratch result directory")
    parser.add_argument("--wasm-tools", default="wasm-tools")
    parser.add_argument("--wasm-opt", default="wasm-opt")
    args = parser.parse_args()
    bench, output = args.bench.resolve(), args.output.resolve()
    output.mkdir()
    sys.path.insert(0, str(bench / "tools"))
    import worker_hot_path as hot

    env = dict(os.environ, WRANGLER_SEND_METRICS="false", WRANGLER_LOG_PATH=str(output / "wrangler.log"))
    directory = hot.EXAMPLES / hot.NAME
    binary = hot.wrangler("benchmark", env, install=False)
    raw = directory / "build/raw.wasm"
    optimized = directory / "build/optimized.wasm"
    receipt = json.loads((bench / "recorded-local.json").read_text())
    raw_contract = hot.wasm_contract(raw, args.wasm_tools, env)
    if raw_contract != receipt["wasm_before_after"]["raw"]:
        raise ValueError("Raw artifact differs from the recorded local build")
    subprocess.run([args.wasm_opt, *hot.OPT_FLAGS, str(raw), "-o", str(optimized)], check=True, env=env)
    optimized_contract = hot.wasm_contract(optimized, args.wasm_tools, env)
    if optimized_contract != receipt["wasm_before_after"]["optimized"]:
        raise ValueError("Binaryen output differs from the recorded local build")

    configs = {}
    packages = {}
    for variant in hot.VARIANTS:
        config = hot.read_json(directory / "wrangler.jsonc")
        config["main"] = str(directory / f"worker-{variant}.ts")
        configs[variant] = output / f"{variant}.json"
        hot.write_json(configs[variant], config)
        packages[variant] = hot.bundle_sizes(binary, directory, configs[variant], output / f"bundle-{variant}", env)

    results = {}
    for label, rows in (("small", 16), ("large", 4097)):
        payload, expected = hot.batch(rows)
        runs = {variant: [] for variant in hot.VARIANTS}
        for index in range(hot.TRIALS):
            for variant in hot.VARIANTS[index:] + hot.VARIANTS[:index]:
                log = output / f"{label}-{variant}-{index}.log"
                runs[variant].append(hot.trial(binary, directory, configs[variant], env, log, payload, expected))
        results[label] = {
            "input_bytes": len(payload),
            "input_sha256": hashlib.sha256(payload).hexdigest(),
            "expected_matches": expected,
            **{variant: {"trials": runs[variant], "summary": hot.summarize(runs[variant])} for variant in hot.VARIANTS},
        }

    verdicts = hot.decisions(results, packages)
    for result in verdicts.values():
        result["meets_budget"] = (
            result["extra_bundle_bytes"] <= result["max_extra_bundle_bytes"]
            and result["large_p95_ratio_to_js"] <= result["large_p95_ratio_to_js_max"]
            and result["small_p95_ratio_to_js"] <= result["small_p95_ratio_to_js_max"]
        )
    info = hot.common(hot.NAME, binary, env, "TypeScript baseline and core Wasm from Rust 1.100.1")
    hot.write_json(output / "local-comparison.json", {
        "schema_version": 1,
        **info,
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "raw_artifact_build": "prebuilt and matched against the recorded artifact contract",
        "optimized_artifact_build": "regenerated from the raw module and matched against the recorded artifact contract",
        "wasm_tools": subprocess.check_output([args.wasm_tools, "--version"], text=True).strip(),
        "binaryen": subprocess.check_output([args.wasm_opt, "--version"], text=True).strip(),
        "optimization_flags": hot.OPT_FLAGS,
        "timing_scope": "Loopback client through verified response parse. Each trial starts a new local workerd process.",
        "cpu": "No provider request CPU measured by this local comparison.",
        "wasm_before_after": {"raw": raw_contract, "optimized": optimized_contract},
        "packages": packages,
        "oracle": {
            "response": {"status": 200, "body_fields": ["matches", "bytes"]},
            "controls": ["empty payload -> 0", "near-miss prefixes plus unterminated WARN final -> 1"],
            "fresh_process_trials_per_cohort": hot.TRIALS,
            "warmups_per_trial": hot.WARMUP,
            "warm_samples_per_trial": hot.MEASURED,
        },
        "results": results,
        "budget": verdicts,
    })
    print(json.dumps(verdicts, indent=2))


if __name__ == "__main__":
    main()
