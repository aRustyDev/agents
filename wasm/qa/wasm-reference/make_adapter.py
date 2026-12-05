#!/usr/bin/env python3
"""Package the lookup evidence for the synthetic v1 handoff test."""

import argparse
import json
import os
from pathlib import Path

QA = Path(__file__).resolve().parent
APP = 'app-document-search'
FINDING = 'finding-tinygo-version'
INDEXER = 'svc-indexer'


def relative(path, directory):
    return Path(os.path.relpath(path, directory)).as_posix()


def manifest(root, kind, inputs, artifacts):
    data = {
        'schema_version': 1,
        'kind': kind,
        'application_id': APP,
        'environment': None,
        'inputs': inputs,
        'artifacts': artifacts,
    }
    (root / 'bundle.json').write_text(json.dumps(data, indent=2) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('indexer', type=Path, help='Verified native Indexer bundle directory')
    parser.add_argument('output', type=Path, help='New directory for the adapter bundles')
    args = parser.parse_args()
    indexer = args.indexer.resolve(strict=True) / 'index.md'
    if f'<a id="{INDEXER}"></a>' not in indexer.read_text():
        parser.error(f'Indexer index must contain the {INDEXER} anchor')

    evidence = json.loads((QA / 'receipts/lookups.json').read_text())
    evidence['lookups'] = [lookup for lookup in evidence['lookups'] if lookup['id'] in
                           {'tinygo-reactor', 'unknown-tinygo-version'}]
    claim = evidence['lookups'][0]
    evaluation, plan = (args.output.resolve() / name for name in ('evaluation', 'plan'))
    args.output.mkdir(parents=True, exist_ok=False)
    evaluation.mkdir()
    plan.mkdir()
    (evaluation / 'lookup-evidence.json').write_text(json.dumps(evidence, indent=2) + '\n')
    (evaluation / 'index.md').write_text(f'''# Synthetic Wasm reference evaluation

<a id="{APP}"></a>

This format fixture uses the Document Search envelope to exercise the handoff checker. The Wasm evidence applies to the independent TinyGo Worker example.

<a id="{FINDING}"></a>

## TinyGo reactor flags are version scoped

{claim['answer']} The canonical OKF record is `{claim['document']}` with UUID `{claim['document_uuid']}` and source `{claim['source_id']}` (`{claim['global_source_id']}`). An unknown version requires version identification before a consumer applies the flags. [Lookup evidence](lookup-evidence.json) · [TinyGo 0.45.0 flag definition]({claim['exact_lookup']['versioned_url']})
''')
    evaluation_link = relative(evaluation / 'index.md', plan)
    indexer_link = relative(indexer, plan)
    (plan / 'index.md').write_text(f'''# Synthetic Wasm reference consumer plan

<a id="{APP}"></a>

This plan tests reference handoffs for the Document Search fixture envelope.

<a id="task-confirm-tinygo-version"></a>

## Confirm the TinyGo build scope

Resolve the source UUID and version in the [TinyGo lookup finding]({evaluation_link}#{FINDING}). Give a build consumer the recorded flags for TinyGo 0.45.0 and qualify an unknown or mismatched version.

<a id="task-trace-indexer-record"></a>

## Trace the independent Indexer record

Follow the [Indexer service record]({indexer_link}#{INDEXER}) to exercise a second upstream source. This task checks record resolution for the Document Search fixture. The TinyGo example is a synthetic exercise outside that service design.
''')
    manifest(evaluation, 'evaluation', ['lookup-evidence.json'], ['index.md', 'lookup-evidence.json'])
    manifest(plan, 'plan', [evaluation_link, indexer_link], ['index.md'])
    print(f'Evaluation: {evaluation}\nPlan: {plan}')


if __name__ == '__main__':
    main()
