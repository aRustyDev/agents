#!/usr/bin/env python3
"""Place the observed rollback receipt into the scratch v1 handoff test."""

import argparse
import json
import os
from pathlib import Path
import shutil

APP = "app-document-search"
FINDING = "finding-restored-a-reads-b"
INDEXER = "svc-indexer"


def manifest(root, kind, inputs, artifacts):
    value = {"schema_version": 1, "kind": kind, "application_id": APP,
             "environment": None, "inputs": inputs, "artifacts": artifacts}
    (root / "bundle.json").write_text(json.dumps(value, indent=2) + "\n")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("indexer", type=Path, help="Verified Indexer bundle directory")
    cli.add_argument("receipt", type=Path, help="Fresh operator rollback receipt")
    cli.add_argument("discovery", type=Path, help="Rollback receipt produced by the positive discovery chat")
    cli.add_argument("output", type=Path, help="New scratch output directory")
    args = cli.parse_args()

    indexer = (args.indexer / "index.md").resolve(strict=True)
    if f'<a id="{INDEXER}"></a>' not in indexer.read_text():
        cli.error(f"Indexer record {INDEXER} is missing")
    receipt = json.loads(args.receipt.read_text())
    identity = receipt["restored_identity"]
    row = receipt["retained_d1"]
    if (identity["release"] != "A" or row["writer"] != "B"
            or receipt["workload_status"] != 200
            or receipt["retained_http"]["value"] != row["value"]):
        cli.error("Expected a verified A response retaining B's write")

    discovery = json.loads(args.discovery.read_text())
    retained = discovery["retained_row"]
    restored = discovery["stages"][-1]
    responses = {probe["name"]: probe for probe in restored["http"]}
    version = responses["restored-version"]
    read = responses["restored-reads-b"]
    row_from_discovery = {field: retained[field] for field in ("key", "value", "writer")}
    if (discovery["outcome"] != "pass" or retained["writer"] != "B" or version["status"] != 200
            or version["body"] != identity or read["status"] != 200
            or read["path"] != f"/records/{retained['key']}"
            or read["body"] != {"value": retained["value"]}
            or row_from_discovery not in discovery["independent_d1_after_rollback"]["results"][0]):
        cli.error("Discovery output lacks a verified A response retaining B's write")

    args.output.mkdir(parents=True, exist_ok=False)
    evaluation = args.output / "evaluation"
    plan = args.output / "plan"
    evaluation.mkdir()
    plan.mkdir()
    evidence = "operator-release-receipt.json"
    observed = "discovery-release-receipt.json"
    shutil.copyfile(args.receipt, evaluation / evidence)
    shutil.copyfile(args.discovery, evaluation / observed)
    (evaluation / "index.md").write_text(f"""# Synthetic Wasm rollback evaluation

<a id="{APP}"></a>

This synthetic local workerd rehearsal uses the Document Search envelope for the format test. The Rust Worker is an independent fixture.

<a id="{FINDING}"></a>

## Restored A reads the write from B

A served the retained record from the discovery run with Wasm SHA-256 `{identity['wasm_sha256']}`. Its HTTP read returned `{retained['value']}` for `{retained['key']}` and direct D1 readback identified B as writer. The separate operator rehearsal verified the same A guest bytes and read its own B-written record. [Discovery receipt]({observed}) · [Operator receipt]({evidence})
""")
    evaluation_link = "../evaluation/index.md"
    indexer_link = Path(os.path.relpath(indexer, start=plan)).as_posix()
    (plan / "index.md").write_text(f"""# Synthetic Wasm rollback consumer plan

<a id="{APP}"></a>

<a id="task-read-after-restore"></a>

## Verify retained state after restoring A

Use the [rollback finding]({evaluation_link}#{FINDING}) to match A's bytes and read the recorded key through A. Compare the returned value with the recorded D1 row.

<a id="task-trace-indexer"></a>

## Resolve the native Indexer handoff

Follow the [Indexer service record]({indexer_link}#{INDEXER}) to locate the Indexer owner's operating criteria in the verified Document Search bundle. This separate task tests the second source link.
""")
    manifest(evaluation, "evaluation", [observed, evidence], ["index.md", observed, evidence])
    manifest(plan, "plan", [evaluation_link, indexer_link], ["index.md"])


if __name__ == "__main__":
    main()
