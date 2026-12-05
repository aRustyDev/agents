# Measurement documentation proposal

Suggested addition to the canonical [measurement guide](../../../content/skills/wasm-engineering/docs/refs/guides/measure.md), UUID `3448154d-d557-43b6-9e05-79c226b390a9`.

- In the artifact and bundle comparison, count the compiled core module and the emitted JS and Wasm before compression. When a budget is expressed in compressed bytes, state the compression method, options and whether module members are compressed separately or as a transport body. On this local fixture, Binaryen 133 reduced the core module from 95 to 90 bytes. The emitted package grew from 737 to 768 bytes, while the level-9 per-member gzip sum stayed at 512 bytes. The existing guide's distinction between binary size and bundle size explains the first two figures. The new receipt adds the compressed comparison. [Tuning evidence](receipts/measurement/tuning-v1.json)
- Consider referring to a versioned consumer receipt where the workflow ends in a build handoff. Recompute one raw-sample summary, verify staged artifact digests and rerun an independent equivalence check against the selected bytes. In this fixture, six independent checksum cases and the constant-zero negative control differentiated valid and invalid optimization candidates. [Consumer result](receipts/measurement/build-consumer.json)

The canonical corpus retains its original OKF v0.3 root and metadata. OpenLore and QMD used that same root. The local evidence supports a proposed guide change and makes no hosted measurement claim.
