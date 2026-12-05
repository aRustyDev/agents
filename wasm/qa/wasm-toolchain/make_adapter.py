"""Exercise v1 handoffs with the actual Wasm decision and the native Indexer."""

import argparse
import json
import os
from pathlib import Path
import shutil


APP = "app-document-search"
FINDING = "finding-port-cpu-budget"
INDEXER = "svc-indexer"


def manifest(folder, kind, inputs, evidence=()):
    data = {
        "schema_version": 1,
        "kind": kind,
        "application_id": APP,
        "environment": None,
        "inputs": inputs,
        "artifacts": ["index.md", *evidence],
    }
    (folder / "bundle.json").write_text(json.dumps(data, indent=2) + "\n")


def package(receipt, indexer, output):
    data = json.loads(receipt.read_text())
    if (data["schema_version"], data["skill"]) != (1, "wasm-toolchain"):
        raise ValueError("Expected a wasm-toolchain v1 decision receipt")
    if f'<a id="{INDEXER}"></a>' not in indexer.read_text():
        raise ValueError(f"Expected an Indexer index with anchor {INDEXER}")
    evaluation, plan = output / "evaluation", output / "plan"
    output.mkdir()
    evaluation.mkdir()
    plan.mkdir()
    shutil.copyfile(receipt, evaluation / "decision.json")
    js = data["measured"]["js"]["large"]["cpu_ms"]["p95"]
    tinygo = data["measured"]["tinygo"]["large"]["cpu_ms"]["p95"]
    limit = data["changed_policy"]["large_cpu_p95_limit_ms"]
    (evaluation / "index.md").write_text(f"""# Synthetic Wasm port evaluation

<a id="{APP}"></a>

This exercise uses the Document Search envelope for format verification. Its Wasm scan fixture is independent of the Indexer.

<a id="{FINDING}"></a>

## Port decision from matched Workers samples

The hosted replay records {js} ms large warm CPU p95 for JavaScript and {tinygo} ms for TinyGo. The original minimum savings rejects the port. A synthetic budget allowing up to {limit} ms large warm CPU p95 admits TinyGo, which ranks ahead of Rust on large warm latency. The receipt identifies the original inputs, gating cohorts, canonical OKF UUID, matched source ID, and consumer contract. [Versioned decision and evidence](decision.json)
""")
    evaluation_link = "../evaluation/index.md"
    indexer_link = Path(os.path.relpath(indexer, plan)).as_posix()
    (plan / "index.md").write_text(f"""# Synthetic Wasm decision consumer plan

<a id="{APP}"></a>

This plan exercises the Document Search bundle format with an independent synthetic Wasm exercise.

<a id="task-replay-port-decision"></a>

## Reproduce the port gate

Read the [port finding]({evaluation_link}#{FINDING}) and replay the CPU rules against its matched data. Send the 200 ms small-warm measurement to tuning under the original policy. Send the TinyGo build contract downstream only for the alternative budget.

<a id="task-trace-indexer"></a>

## Resolve the independent Indexer handoff

Follow the native [Indexer service record]({indexer_link}#{INDEXER}) to verify a second upstream source with a stable ID.
""")
    manifest(evaluation, "evaluation", ["decision.json"], ("decision.json",))
    manifest(plan, "plan", [evaluation_link, indexer_link])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("indexer", type=Path, help="Verified native v1 Indexer index.md")
    parser.add_argument("output", type=Path, help="New output directory")
    args = parser.parse_args()
    package(args.receipt.resolve(strict=True), args.indexer.resolve(strict=True), args.output.resolve())
