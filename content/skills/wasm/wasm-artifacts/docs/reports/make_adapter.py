"""Package the observed Wasm handoff in synthetic microservice v1 bundles."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil


def write_manifest(bundle, kind, inputs, artifacts):
    value = {"schema_version": 1, "kind": kind, "application_id": "app-document-search",
             "environment": None, "inputs": inputs, "artifacts": ["index.md", *artifacts]}
    (bundle / "bundle.json").write_text(json.dumps(value, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v1", type=Path, help="verified Indexer v1 bundle")
    parser.add_argument("evidence", type=Path, help="directory with inventory.json and handoff.json")
    parser.add_argument("output", type=Path, help="new adapter directory")
    args = parser.parse_args()
    upstream = args.v1.resolve() / "index.md"
    if 'id="svc-indexer"' not in upstream.read_text():
        parser.error("expected the verified Indexer service record")

    inventory_path = args.evidence / "inventory.json"
    inventory = json.loads(inventory_path.read_text())
    handoff = json.loads((args.evidence / "handoff.json").read_text())
    cases = handoff["cases"]
    replacement = cases["replacement"]
    if (handoff["inventory_sha256"] != hashlib.sha256(inventory_path.read_bytes()).hexdigest()
            or replacement["sha256"] != inventory["artifacts"]["replacement"]["sha256"]
            or cases["original"]["exit"] != 0 or replacement["exit"] != 0
            or replacement["result"]["result"] != cases["original"]["result"]["result"]
            or cases["control"]["exit"] != 1):
        parser.error("the evidence does not show the expected digest and loader outcomes")

    evaluation = args.output / "evaluation"
    plan = args.output / "plan"
    evaluation.mkdir(parents=True)
    plan.mkdir()
    evidence = ["inventory.json", "handoff.json"]
    for name in evidence:
        shutil.copyfile(args.evidence / name, evaluation / name)
    write_manifest(evaluation, "evaluation", evidence, evidence)
    (evaluation / "index.md").write_text(f"""# Synthetic Wasm artifact evaluation

<a id="app-document-search"></a>

This synthetic exercise uses the Document Search envelope to check the v1 handoff format. Its Wasm fixture is an independent Node.js module.

<a id="finding-compatible-replacement"></a>

## The loader accepts a compatible replacement

Stripping the optional `name` section preserved the core contract, including the required `contract.fixture` payload. The loader returned {replacement['result']['result']} for input {replacement['result']['input']} through `answer` on both binaries and rejected the structurally valid control with a renamed export. The accepted replacement digest is `{replacement['sha256']}`. [Artifact inventory](inventory.json) · [Versioned loader receipt](handoff.json)
""")
    eval_link = "../evaluation/index.md"
    indexer_link = Path(os.path.relpath(upstream, plan.resolve())).as_posix()
    write_manifest(plan, "plan", [eval_link, indexer_link], [])
    (plan / "index.md").write_text(f"""# Synthetic Wasm artifact consumer plan

<a id="app-document-search"></a>

<a id="task-verify-replacement"></a>

## Verify the replacement at the loader boundary

Use the inventory and digest in the [compatible replacement finding]({eval_link}#finding-compatible-replacement). Invoke `answer` with the recorded input and check the result. Verify that the renamed control is rejected.

<a id="task-trace-indexer"></a>

## Resolve the independent Indexer record

Follow the [Indexer service record]({indexer_link}#svc-indexer) to exercise a second upstream bundle. This task checks record resolution in the published Document Search snapshot. The synthetic Wasm exercise uses a separate fixture.
""")


if __name__ == "__main__":
    main()
