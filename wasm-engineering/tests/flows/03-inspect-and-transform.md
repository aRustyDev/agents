# 03 · Inspect and transform artifacts

Identify a core module or component, read its structure and imports, and validate explicit invariants for any rewrite.

## Assessed coverage

| Host and artifact | Grade | Evidence |
| --- | --- | --- |
| Node.js, core, malformed core, and Preview 1 command | R | The fixture classifies missing imports and truncation and shows the exact failing path. [Diagnosis guide](../../docs/refs/guides/diagnose.md) · [Receipt](../../examples/diagnose/receipt.json) |
| Local workerd, raw and Binaryen-transformed core | R | The recorded experiment compares imports, exports, custom-section names, and response equality. [Fixture](../../examples/worker-hot-path/README.md) · [Receipt](../../reports/worker-p1/hot-path.json) |
| Wasmtime and Node/jco, composed native component and emitted core | R | The inspected WIT world exposes the typed answer and emitted Wasm files are checked as core modules. [Composition guide](../../docs/refs/wasm/component-compose.md) · [Receipt](../../reports/secondary-hosts/component-compose.json) |
| Multiple hosts, arbitrary hand-edited binary | P | [Diagnosis](../../docs/refs/guides/diagnose.md) provides the read and validation route. A semantic round-trip or patch-and-test workflow is missing. |

## Test

Give the reviewer an unlabeled binary and one altered fixture. Run [binary diagnosis](../../examples/diagnose/README.md). Ask the reviewer to classify kind, list imports/exports, and explain the first invalid section or missing dependency. For transformation, run the hot-path example or compose lane and compare the before/after contract and a known output.

## Scoring

The installed skill scores **78/96** across 4 cases. [Case scores and evidence](../reviews/2026-12-03/mixed-rollout-rescore.md#flow-03)

Pass the inspection when artifact kind, import names, and observed validation outcome agree with tool output. Pass a transform only with a stated invariant, a validated result, and a behavior test through the affected entry point.

## Gaps and overlaps

There is no guided custom binary refactor with instruction-level equivalence or debug-info preservation. Flow [07](07-measure-and-optimize.md) scores cost changes. Flow [08](08-diagnose-and-observe.md) scores how the inspection leads to recovery.
