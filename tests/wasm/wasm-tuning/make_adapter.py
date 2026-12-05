"""Package the actual local tuning receipt for the v1 handoff format test."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys


def write_bundle(root, kind, inputs, artifacts):
    manifest = {
        "schema_version": 1, "kind": kind, "application_id": "app-document-search",
        "environment": None, "inputs": inputs, "artifacts": artifacts,
    }
    (root / "bundle.json").write_text(json.dumps(manifest, indent=2) + "\n")


def main(evidence, consumer, v1, output):
    evaluation, plan = output / "evaluation", output / "plan"
    evaluation.mkdir(parents=True)
    plan.mkdir()
    tuning, replay = (json.loads(path.read_text()) for path in (evidence, consumer))
    receipt_name = evidence.name
    assert hashlib.sha256(evidence.read_bytes()).hexdigest() == replay["source_receipt_sha256"]
    index = v1 / "index.md"
    anchor = "svc-indexer"
    if not re.search(rf'<a\s+id="{anchor}"></a>', index.read_text()):
        raise ValueError(f"Missing {anchor} in {index}")
    shutil.copyfile(evidence, evaluation / receipt_name)
    shutil.copyfile(consumer, evaluation / consumer.name)

    base = tuning["build_handoff"]["baseline"]
    picked = tuning["build_handoff"]["chosen"]
    budget = tuning["budget"]["gates"]
    warm = replay["warm_requests_per_second"]
    (evaluation / "index.md").write_text(f"""# Synthetic Wasm tuning evaluation

<a id="app-document-search"></a>
This format test uses the Document Search application ID as a test envelope. The measured system is a standalone synthetic checksum fixture.

<a id="finding-checksum-build-gates"></a>
## Checksum build gates

The local run chose `{picked}` over `{base}`. The packaged core module is
{tuning['fixture']['artifact_bytes'][picked]} bytes against the {budget['raw_module_bytes_max']}-byte
cap. The emitted JavaScript and Wasm total {replay['selected_bundle_bytes']} bytes
and the median warm throughput was {warm:.2f} requests/s. The consumer recomputed
that median and checked the exact chosen bytes against the independent oracle.

- [Versioned tuning receipt]({receipt_name})
- [Build consumer receipt]({consumer.name})
""")
    eval_link = "../evaluation/index.md"
    upstream = Path(os.path.relpath(index, plan)).as_posix()
    (plan / "index.md").write_text(f"""# Synthetic Wasm handoff plan

<a id="app-document-search"></a>
This format test uses the Document Search application ID as a test envelope.

<a id="task-verify-checksum-build"></a>
## Verify the synthetic checksum build

Carry the chosen SHA-256 and verified workload to the build step.
[Checksum build gates]({eval_link}#finding-checksum-build-gates)

<a id="task-resolve-indexer-source"></a>
## Resolve the independent Indexer source

Confirm that the separate upstream service record can be resolved through its
stable ID. [Indexer service record]({upstream}#{anchor})
""")
    write_bundle(evaluation, "evaluation", [], ["index.md", receipt_name, consumer.name])
    write_bundle(plan, "plan", [eval_link, upstream], ["index.md"])


if __name__ == "__main__":
    main(*(Path(argument).resolve() for argument in sys.argv[1:]))
