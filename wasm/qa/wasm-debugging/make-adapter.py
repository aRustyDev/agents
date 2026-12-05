"""Package the real Wasm diagnosis for the synthetic v1 handoff test."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil

APP = "app-document-search"
FINDING = "finding-worker-import"
INDEXER = "svc-indexer"


def relative(path, directory):
    return Path(os.path.relpath(path, directory)).as_posix()


def manifest(root, kind, inputs, artifacts):
    data = {"schema_version": 1, "kind": kind, "application_id": APP, "environment": None,
            "inputs": inputs, "artifacts": artifacts}
    (root / "bundle.json").write_text(json.dumps(data, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("indexer", type=Path, help="Verified native Indexer bundle directory")
    parser.add_argument("diagnostic", type=Path, help="Versioned Wasm diagnosis from check-wasm.py")
    parser.add_argument("output", type=Path, help="New private directory for the adapter bundles")
    args = parser.parse_args()
    indexer = (args.indexer / "index.md").resolve(strict=True)
    if f'<a id="{INDEXER}"></a>' not in indexer.read_text():
        parser.error(f"Indexer index must contain the {INDEXER} anchor")
    receipt = json.loads(args.diagnostic.read_text())
    original, repaired = (receipt["link"][key] for key in ("original", "repaired"))
    if receipt["schema_version"] != 1 or original["exit"] != 1 or repaired["exit"] != 0:
        parser.error("Expected a v1 diagnosis with observed Worker failure and recovery")

    evaluation, plan = (args.output.resolve() / name for name in ("evaluation", "plan"))
    args.output.mkdir(parents=True)
    evaluation.mkdir()
    plan.mkdir()
    evidence = evaluation / "diagnostic.json"
    shutil.copyfile(args.diagnostic, evidence)
    evidence_digest = sha256(evidence.read_bytes()).hexdigest()
    (evaluation / "index.md").write_text(f"""# Synthetic Wasm debugging evaluation

<a id="{APP}"></a>

This exercise uses the Document Search fixture envelope. The local Wasm example is independent of the Indexer implementation.

<a id="{FINDING}"></a>

## Worker linking fails on an import field mismatch

The core guest with SHA-256 `{receipt['artifact']['sha256']}` requires `fixture.increment`. The loader supplied `fixture.next`, and the Worker test exited {original['exit']} with `{receipt['link']['exception']}`. Renaming the loader field made the original entry point exit {repaired['exit']} and return `{repaired['stdout'].strip()}`. The Node control returned the same value. The v1 receipt has SHA-256 `{evidence_digest}`. [Wasm diagnostic evidence](diagnostic.json)
""")

    evaluation_link = relative(evaluation / "index.md", plan)
    indexer_link = relative(indexer, plan)
    (plan / "index.md").write_text(f"""# Synthetic Wasm debugging consumer plan

<a id="{APP}"></a>

This adapter exercises v1 planning handoffs using the Document Search fixture envelope.

<a id="task-replay-worker-import"></a>

## Replay the confirmed import repair

Use the receipt in the [Worker import finding]({evaluation_link}#{FINDING}) to replay the failing entry point and the correction with the same guest SHA-256.

<a id="task-follow-indexer-record"></a>

## Resolve the Indexer service record

Follow the [Indexer service record]({indexer_link}#{INDEXER}) as a separate upstream source. This task checks record resolution in Document Search. The Wasm exercise is synthetic and makes no claim about the Indexer implementation.
""")
    manifest(evaluation, "evaluation", ["diagnostic.json"], ["index.md", "diagnostic.json"])
    manifest(plan, "plan", [evaluation_link, indexer_link], ["index.md"])


if __name__ == "__main__":
    main()
