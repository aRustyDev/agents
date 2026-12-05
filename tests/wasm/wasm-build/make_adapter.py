#!/usr/bin/env python3
"""Generate a synthetic v1 evaluation and plan from a real Wasm build receipt."""

import argparse
import json
import os
import shutil
from pathlib import Path


def manifest(root, kind, inputs, artifacts):
    (root / "bundle.json").write_text(json.dumps({
        "schema_version": 1,
        "kind": kind,
        "application_id": "app-document-search",
        "environment": None,
        "inputs": inputs,
        "artifacts": artifacts,
    }, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("indexer_bundle", type=Path)
    parser.add_argument("build_receipt", type=Path)
    parser.add_argument("output", type=Path, help="A new output directory")
    args = parser.parse_args()

    indexer = (args.indexer_bundle / "index.md").resolve(strict=True)
    if '<a id="svc-indexer"></a>' not in indexer.read_text():
        parser.error("verified Indexer index must contain svc-indexer")
    receipt = json.loads(args.build_receipt.read_text())
    wasm = next(item for item in receipt["files"] if item["path"] == "build/main.wasm")
    output = args.output.resolve()
    output.mkdir()
    evaluation, plan = output / "evaluation", output / "plan"
    evaluation.mkdir()
    plan.mkdir()
    shutil.copyfile(args.build_receipt, evaluation / "build-evidence.json")

    (evaluation / "index.md").write_text(f"""# Synthetic Wasm build evaluation

<a id="app-document-search"></a>

This format test uses the Document Search fixture envelope. The Wasm evidence describes an independent TinyGo Worker.

<a id="finding-tinygo-reactor-package"></a>

## Verified reactor and Wrangler sidecar

TinyGo {receipt["versions"]["tinygo"]} produced a core reactor with SHA-256 `{wasm["sha256"]}`. The Wrangler sidecar matches the guest bytes. The evidence records the matching glue, typed exports and initialization order. [Build evidence](build-evidence.json)
""")
    evaluation_input = "../evaluation/index.md"
    indexer_input = Path(os.path.relpath(indexer, plan)).as_posix()
    (plan / "index.md").write_text(f"""# Synthetic Wasm integration plan

<a id="app-document-search"></a>

The Wasm exercise is synthetic and independent of the Document Search implementation.

<a id="task-check-reactor-package"></a>

## Verify the integration inputs

Recompute the guest and glue digests and confirm `add(i32, i32) -> i32` from the [build finding]({evaluation_input}#finding-tinygo-reactor-package) before wiring the package into a Worker.

<a id="task-confirm-indexer-record"></a>

## Trace the independent Indexer handoff

Resolve the [Indexer service record]({indexer_input}#svc-indexer) to verify a second source in the planning handoff.
""")
    manifest(evaluation, "evaluation", ["build-evidence.json"], ["index.md", "build-evidence.json"])
    manifest(plan, "plan", [evaluation_input, indexer_input], ["index.md"])


if __name__ == "__main__":
    main()
