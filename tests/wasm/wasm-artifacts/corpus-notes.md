# Corpus maintainer note

Consider adding a brief contract-preserving rewrite example beside the validation commands in the canonical [binary diagnosis guide](../../../content/skills/wasm-engineering/docs/refs/guides/diagnose.md). Keep UUID `0e6afa9f-f3b0-4d43-8718-8ca14361b27b`, source `s1` with ID `src-f1a1d8754ad77a16`, and the existing review and verification events when assessing the addition.

The current guide describes `validate`, `print` and WIT recovery. The flow-03 criteria call out a scoped binary rewrite and host behavior test. In this role's replay, wasm-tools 1.264.0 stripped only `name` with `strip --delete '^name$'`. The retained bytes were identical, including the `contract.fixture` payload. Node.js invoked `answer(40)` and returned `42` before and after. The structural validator accepted the renamed control, and the loader rejected it before invocation. The guide could show this distinction and direct readers to declare which sections are required before stripping. [Pinned tool help](receipts/wasm-tools-strip-help.txt) · [Inventory](receipts/inventory.json) · [Loader receipt](receipts/handoff.json)

The change is proposed here for the corpus maintainer. The existing component guide already covers typed interface extraction for this role.
