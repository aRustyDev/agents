#!/usr/bin/env python3
"""Create a v1 evaluation and two-source plan from a passing native host receipt."""

import argparse
import json
import os
from pathlib import Path
import shutil

APP = "app-document-search"
FINDING = "finding-tinygo-worker-call"
SERVICE = "svc-indexer"
EVIDENCE = "host-evidence.json"


def write_manifest(directory, kind, inputs, artifacts):
    manifest = {
        "schema_version": 1,
        "kind": kind,
        "application_id": APP,
        "environment": None,
        "inputs": inputs,
        "artifacts": artifacts,
    }
    (directory / "bundle.json").write_text(json.dumps(manifest, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v1_indexer", type=Path)
    parser.add_argument("host_receipt", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    source = args.v1_indexer.resolve(strict=True) / "index.md"
    if f'<a id="{SERVICE}"></a>' not in source.read_text():
        parser.error(f"Indexer index lacks the {SERVICE} record")
    report = json.loads(args.host_receipt.read_text())
    if report["schema_version"] != 1:
        parser.error("Unsupported host receipt schema")
    tinygo = report["checks"]["tinygo"]
    results = tinygo["requests"]
    assert [(r["status"], r["body"]) for r in results["sequential"]] == [(200, "42")] * 2
    assert (results["changed_operand"]["status"], results["changed_operand"]["body"]) == (200, "43")
    digest = tinygo["input_wasm_sha256"]
    assert digest == tinygo["bundled_wasm_sha256"]
    evaluation = args.output.resolve() / "evaluation"
    plan = args.output.resolve() / "plan"
    args.output.mkdir()
    evaluation.mkdir()
    plan.mkdir()
    shutil.copyfile(args.host_receipt, evaluation / EVIDENCE)
    (evaluation / "index.md").write_text(f"""# Synthetic Wasm integration evaluation

<a id="{APP}"></a>

This evaluation uses the Document Search envelope to test the handoff format. The TinyGo Worker is an independent synthetic exercise.

<a id="{FINDING}"></a>

## TinyGo reactor call verified over local HTTP

The bundled core Wasm matched the producer SHA-256 `{digest}`. The local Worker returned HTTP 200 with `42` on `GET /` for `19 + 23` and `43` for `GET /?right=24`. Each request creates a fresh Go runtime and guest instance. [Native v1 host receipt]({EVIDENCE})
""")
    write_manifest(evaluation, "evaluation", [EVIDENCE], ["index.md", EVIDENCE])
    evaluation_index = "../evaluation/index.md"
    indexer_index = Path(os.path.relpath(source, plan)).as_posix()
    (plan / "index.md").write_text(f"""# Synthetic Wasm integration consumer plan

<a id="{APP}"></a>

<a id="task-repeat-tinygo-http-call"></a>

## Repeat the synthetic Worker call

Use the [verified HTTP route and artifact digest]({evaluation_index}#{FINDING}) to repeat the default and changed-input cases with a fresh instance per request.

<a id="task-resolve-indexer-service"></a>

## Resolve the Document Search Indexer

Trace the [Indexer service record]({indexer_index}#{SERVICE}) to prove the same plan can consume the verified service inventory as a second source. The Worker exercise uses synthetic arithmetic.
""")
    write_manifest(plan, "plan", [evaluation_index, indexer_index], ["index.md"])


if __name__ == "__main__":
    main()
