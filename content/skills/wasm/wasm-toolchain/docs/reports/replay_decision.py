"""Produce and consume the versioned decision from a verified hosted replay."""

import argparse
import hashlib
import json
from pathlib import Path
import sys


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evaluate(bench, guide):
    sys.path.insert(0, str(bench / "tools"))
    import first_request as matched
    import hosted_hot_path as hot

    original_file = bench / "reports/worker-p0/hosted-hot-path.json"
    matched_file = original_file.with_name("hosted-first-request.json")
    hot.verify(original_file)
    matched.verify(matched_file)
    original, data = (json.loads(path.read_text()) for path in (original_file, matched_file))
    protocol = json.loads(hot.PROTOCOL.read_text())
    base = hot.decide(protocol, data["gate_samples"], original["bundle_bytes"])
    js_cpu = base["summary"]["js"]["large"]["cpu_ms"]["p95"]

    # Rerank the same observations with one changed policy dimension.
    # Both original CPU-improvement checks express the same minimum CPU gain.
    allowance_ms = 3
    cpu_limit = js_cpu + allowance_ms
    alternatives = {}
    for name in hot.LANGS[1:]:
        gate = base["gates"][name]
        alternatives[name] = {
            key: passed for key, passed in gate.items()
            if key not in ("large_cpu_p95_ratio_to_js_max", "large_absolute_cpu_saving")
        }
        alternatives[name]["large_cpu_p95_within_overhead"] = (
            base["summary"][name]["large"]["cpu_ms"]["p95"] <= cpu_limit
        )
    eligible = sorted(
        (name for name, gates in alternatives.items() if all(gates.values())),
        key=lambda name: (
            base["summary"][name]["large"]["cpu_ms"]["p95"],
            base["summary"][name]["large"]["latency_ms"]["p95"],
            original["bundle_bytes"][name]["raw_bytes"],
        ),
    )
    if base["decision"] != "no justified port; JS misses budget" or eligible != ["tinygo", "rust"]:
        raise ValueError(f"Unexpected decisions for the verified fixture: {base['decision']}, {eligible}")
    return {
        "schema_version": 1,
        "skill": "wasm-toolchain",
        "experiment": "UTF-8 WARN-space line count using a private Workers service binding",
        "evidence_scope": "Historical hosted Workers receipt, replayed offline from raw gate samples",
        "host": "Cloudflare Workers; hosted runtime revision unreported",
        "build_and_preflight": original["preflight"]["toolchain"],
        "compatibility_date": original["preflight"]["compatibility_date"],
        "compatibility_flags": [],
        "targets": {
            "js": "JavaScript Worker module",
            "rust": "wasm32-unknown-unknown core Wasm, request-local instance with explicit buffer ABI",
            "go": "GOOS=js GOARCH=wasm core Wasm command, matched Go shim and host callback",
            "tinygo": "wasm core Wasm reactor, matched TinyGo shim and request-local initialization",
        },
        "guide": {
            "path": "docs/refs/cloudflare/hot-path-port.md",
            "okf_id": "c5413e9a-b9f1-4102-8079-f282e008ad25",
            "source": "urn:wasm-engineering:receipts:hosted-first-request",
            "source_id": "matched-first",
            "sha256": sha256(guide),
        },
        "source_hashes": {
            **{path.relative_to(bench).as_posix(): sha256(path) for path in (original_file, matched_file, hot.PROTOCOL)},
        },
        "inputs": original["preflight"]["payloads"],
        "oracle": "Upstream verifiers checked byte and match counts plus request-to-version CPU joins for all samples",
        "gate_sample_count": len(data["gate_samples"]),
        "diagnostic_sample_count_excluded": len(data["diagnostic"]),
        "protocol": protocol,
        "package_bytes": original["bundle_bytes"],
        "measured": base["summary"],
        "original_policy": {
            "decision": "reject",
            "action": "Keep JavaScript deployed and measure its small-warm client latency miss",
            "gates": base["gates"],
        },
        "changed_policy": {
            "decision": "accept",
            "scope": "Synthetic budget change applied to the same measurements",
            "change": "Allow up to 3 ms extra large warm p95 CPU in place of the minimum large CPU saving",
            "large_cpu_p95_limit_ms": cpu_limit,
            "gates": alternatives,
            "ranking": eligible,
            "action": f"Build {eligible[0]} for this alternative budget",
        },
        "handoffs": {
            "tuning": {
                "metric": "Small warm end-to-end p95 <= 200 ms, measured through the same private binding",
                "payload": "Exact small payload in inputs, 533 bytes and 4 matches",
                "control": "Fixed-answer no-op after the same bounded body read, with an untimed same-length nonmatching payload",
                "sample_plan": "Eight activation blocks of eight alternating matched scanner/no-op pairs. Exclude first requests and three warmups per block.",
                "trace_join": "Join by trial and version. Record proxy preparation, binding fetch-to-headers and response drain with provider request CPU and available wall time.",
                "stop": "If scanner p95 exceeds 200 ms again, locate the divergent span before reconsidering a port. If it passes, verify the baseline under the intended route and budget.",
            },
            "build": {
                "guide": "docs/refs/cloudflare/tinygo-worker.md",
                "compiler": original["preflight"]["toolchain"]["tinygo"],
                "binaryen": "133",
                "command": "tinygo build -target=wasm -buildmode=c-shared -o guest.wasm .",
                "source": "examples/worker-hot-path/hosted/{reactor.go,scan.go,standard.go,guest.ts}",
                "shim": "Copy targets/wasm_exec.js from the same TINYGOROOT",
                "format": "core Wasm reactor",
                "initialization": "Statically import the compiled module, create a fresh Go shim and instance per request, await go.run(instance), copy to memory at input_pointer(), then call count_warn_lines(length).",
                "smoke": "533 bytes -> 4; 146381 bytes -> 1025; empty -> 0 and invalid-prefix plus unterminated match control.",
                "worker_compatibility_date": original["preflight"]["compatibility_date"],
                "worker_compatibility_flags": [],
            },
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("produce", "consume"))
    parser.add_argument("bench", type=Path, help="Private source and receipt copy")
    parser.add_argument("guide", type=Path, help="Resolved canonical hot-path guide")
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    calculated = evaluate(args.bench.resolve(), args.guide)
    if args.action == "produce":
        with args.receipt.open("x") as handle:
            handle.write(json.dumps(calculated, indent=2, sort_keys=True) + "\n")
    elif json.loads(args.receipt.read_text()) != calculated:
        parser.error("Decision, handoff, or source fingerprint differs from replay")
    for key in ("original_policy", "changed_policy"):
        print(f"{key}: {calculated[key]['decision']}; {calculated[key]['action']}")


if __name__ == "__main__":
    main()
