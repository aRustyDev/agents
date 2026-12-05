"""Package the real Wasm approval and consumer result in the v1 test format."""

import argparse
import json
import os
from pathlib import Path
import shutil

APP = "app-document-search"
FINDING = "finding-wasm-package-approved"
INDEXER = "svc-indexer"


def manifest(root, kind, inputs, artifacts):
    data = {
        "schema_version": 1,
        "kind": kind,
        "application_id": APP,
        "environment": None,
        "inputs": inputs,
        "artifacts": artifacts,
    }
    (root / "bundle.json").write_text(json.dumps(data, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("indexer", type=Path, help="Verified v1 Indexer bundle")
    parser.add_argument("evidence", type=Path, help="Directory with approval.json and integration.json")
    parser.add_argument("output", type=Path, help="New directory for the evaluation and plan")
    args = parser.parse_args()

    indexer = (args.indexer / "index.md").resolve(strict=True)
    if f'<a id="{INDEXER}"></a>' not in indexer.read_text():
        parser.error(f"Indexer index must contain {INDEXER}")
    approval = json.loads((args.evidence / "approval.json").read_text())
    integration = json.loads((args.evidence / "integration.json").read_text())
    digest = approval["manifest_sha256"]
    if integration["manifest_sha256"] != digest or integration["response"] != {"status": 200, "body": "42"}:
        parser.error("Expected matching Wasm approval and local integration receipts")

    evaluation = args.output / "evaluation"
    plan = args.output / "plan"
    evaluation.mkdir(parents=True)
    plan.mkdir()
    for name in ("approval.json", "integration.json"):
        shutil.copyfile(args.evidence / name, evaluation / name)
    (evaluation / "index.md").write_text(f"""# Synthetic Wasm security evaluation

<a id="{APP}"></a>

The local arithmetic fixture exercises the v1 format in the Document Search test envelope.

<a id="{FINDING}"></a>

## Verify the packaged arithmetic guest

The CMS verification accepted manifest SHA-256 `{digest}` under the enrolled fixture producer. The consumer verified the same manifest, checked the single granted import, and received HTTP 200 with body `42`. [Approval](approval.json) · [Local integration result](integration.json)
""")
    evaluation_input = "../evaluation/index.md"
    indexer_input = Path(os.path.relpath(indexer, plan.resolve())).as_posix()
    (plan / "index.md").write_text(f"""# Synthetic Wasm consumer plan

<a id="{APP}"></a>

<a id="task-reverify-wasm-package"></a>

## Reverify the arithmetic package

Carry the digest and import policy from the [Wasm approval finding]({evaluation_input}#{FINDING}) into the consumer. Reverify before local instantiation.

<a id="task-trace-indexer-record"></a>

## Trace the Document Search handoff

Resolve the [Indexer service record]({indexer_input}#{INDEXER}) as the second real upstream input. The arithmetic exercise is synthetic and describes a separate fixture.
""")
    manifest(evaluation, "evaluation", [], ["index.md", "approval.json", "integration.json"])
    manifest(plan, "plan", [evaluation_input, indexer_input], ["index.md"])


if __name__ == "__main__":
    main()
