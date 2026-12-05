"""Build the synthetic v1 evaluation and two-source plan from a real ABI receipt."""

import argparse
import json
import os
from pathlib import Path
import shutil

APP = "app-document-search"
FINDING = "finding-wasm-buffer-lifecycle"
INDEXER = "svc-indexer"

def relative(path, directory):
    return Path(os.path.relpath(path, directory)).as_posix()

def write_manifest(root, kind, inputs, artifacts):
    data = {"schema_version": 1, "kind": kind, "application_id": APP,
            "environment": None, "inputs": inputs, "artifacts": artifacts}
    (root / "bundle.json").write_text(json.dumps(data, indent=2) + "\n")

def make_adapter(indexer, output, receipt):
    upstream = indexer.resolve(strict=True) / "index.md"
    if f'<a id="{INDEXER}"></a>' not in upstream.read_text():
        raise ValueError(f"Indexer bundle is missing the {INDEXER} anchor")
    result = json.loads(receipt.read_text())
    if result.get("status") != "pass" or result.get("boundary_version") != "worker-utf8-core-v1":
        raise ValueError("Expected a passing worker-utf8-core-v1 consumer receipt")
    observations = {item["id"]: item for item in result["consumer_observations"]}
    growth, rejection = observations["growth"], observations["guest_rejection"]

    evaluation, plan = (output.resolve() / name for name in ("evaluation", "plan"))
    output.mkdir(parents=True, exist_ok=False)
    evaluation.mkdir()
    plan.mkdir()
    name = "wasm-consumer-receipt.json"
    shutil.copyfile(receipt, evaluation / name)
    (evaluation / "index.md").write_text(f"""# Synthetic Wasm design evaluation

<a id="{APP}"></a>

This format test uses the Document Search envelope for an independent Wasm fixture.

<a id="{FINDING}"></a>

## Versioned buffer lifecycle

The consumer ran `worker-utf8-core-v1` against local workerd. The valid vector returned HTTP {growth["status"]} after growing memory by {growth["body"]["growthBytes"]} bytes. The invalid UTF-8 vector returned HTTP {rejection["status"]}. Both responses recorded zero live allocations. The Rust guest allocates. The Worker initializes the instance and releases the allocations it owns. [Consumer execution receipt]({name})
""")
    finding = relative(evaluation / "index.md", plan)
    indexer_link = relative(upstream, plan)
    (plan / "index.md").write_text(f"""# Synthetic Wasm consumer plan

<a id="{APP}"></a>

This plan uses the Document Search envelope to test source links for a synthetic Wasm exercise.

<a id="task-check-wasm-handoff"></a>

## Run the boundary vectors

Replay the two vectors using the versioned contract and receipt in the [buffer lifecycle finding]({finding}#{FINDING}). Confirm which side initializes, allocates, and releases on each path.

<a id="task-trace-indexer-record"></a>

## Trace the Document Search handoff

Resolve the [Indexer service record]({indexer_link}#{INDEXER}) as the plan's second source. Carry the native Indexer record ID through the handoff. The synthetic ABI evidence applies to the independent Wasm fixture.
""")
    write_manifest(evaluation, "evaluation", [name], ["index.md", name])
    write_manifest(plan, "plan", [finding, indexer_link], ["index.md"])
    print(f"Evaluation {evaluation}\nPlan {plan}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("indexer", type=Path, help="Verified native Indexer bundle directory")
    parser.add_argument("output", type=Path, help="New directory for the adapter bundles")
    parser.add_argument("receipt", type=Path, help="Passing native Wasm consumer receipt")
    args = parser.parse_args()
    make_adapter(args.indexer, args.output, args.receipt)
