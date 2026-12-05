"""Package the observed Wasm compatibility receipt in the synthetic v1 format test."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil

APP = "app-document-search"
FINDING = "finding-wrangler-upgrade"


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def manifest(root, kind, inputs, artifacts):
    save(root / "bundle.json", {"schema_version": 1, "kind": kind, "application_id": APP,
                               "environment": None, "inputs": inputs, "artifacts": artifacts})


def relative(path, root):
    return Path(os.path.relpath(path, root)).as_posix()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("indexer", type=Path, help="Verified v1 Indexer bundle")
    parser.add_argument("receipt", type=Path, help="Observed run-compat.py matrix.json")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    indexer = (args.indexer / "index.md").resolve(strict=True)
    assert '<a id="svc-indexer"></a>' in indexer.read_text()
    receipt = json.loads(args.receipt.read_text())
    assert receipt["schema_version"] == 1 and "verdict" in receipt
    rows = receipt["rows"]
    previous = rows["rust-module-baseline"]
    proposed = rows["rust-module-proposed"]
    broken = rows["mismatch"]["actual"]
    restored = rows["restored-arithmetic"]["actual"]
    assert previous["actual"] == proposed["actual"] == restored == {"status": 200, "body": "42"}
    assert broken["status"] == 422 and "./index_bg.js" in broken["body"]
    assert previous["input_wasm_sha256"] == proposed["input_wasm_sha256"]

    root = args.output.resolve()
    root.mkdir()
    evaluation, plan = root / "evaluation", root / "plan"
    evaluation.mkdir()
    plan.mkdir()
    evidence = evaluation / "matrix.json"
    shutil.copyfile(args.receipt, evidence)
    fingerprint = sha256(evidence.read_bytes()).hexdigest()
    (evaluation / "index.md").write_text(f"""# Synthetic Wasm compatibility evaluation

<a id="{APP}"></a>

The Document Search application ID is the format-test envelope. This exercise uses a synthetic local arithmetic Worker.

<a id="{FINDING}"></a>

## The tested Wrangler upgrade preserved the arithmetic result

Wrangler {previous['wrangler']} and workerd {previous['workerd']} served HTTP 200 with body `42`. Wrangler {proposed['wrangler']} and workerd {proposed['workerd']} produced the same result at compatibility date `{proposed['compatibility_date']}` with empty explicit flags. The mismatched guest returned HTTP {broken['status']} and identified the `./index_bg.js` import namespace. Restoring the matched guest returned HTTP {restored['status']} with `{restored['body']}`. The version 1 matrix has SHA-256 `{fingerprint}`. [Observed compatibility matrix](matrix.json)
""")
    eval_input = relative(evaluation / "index.md", plan)
    indexer_input = relative(indexer, plan)
    (plan / "index.md").write_text(f"""# Synthetic Wasm compatibility consumer plan

<a id="{APP}"></a>

<a id="task-replay-wrangler-upgrade"></a>

## Recheck the proposed runtime

Use the command and artifact digests in the [Wrangler upgrade finding]({eval_input}#{FINDING}) to replay both the expected failure and the restored positive.

<a id="task-check-indexer-record"></a>

## Resolve the Document Search service

Follow the [Indexer service record]({indexer_input}#svc-indexer) to test stable upstream record resolution in the same plan. The arithmetic Worker is a synthetic exercise independent of the Indexer implementation.
""")
    manifest(evaluation, "evaluation", ["matrix.json"], ["index.md", "matrix.json"])
    manifest(plan, "plan", [eval_input, indexer_input], ["index.md"])


if __name__ == "__main__":
    main()
