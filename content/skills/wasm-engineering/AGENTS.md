# WASM Engineering maintenance

- Keep `docs/refs/` canonical. Record staged source provenance in OKF, using the matching stable `x-wasm-id` and `id` on typed documents.
- Keep every claim about compatibility, performance, guarantees, or observed errors attached to a host, compiler and target, version, and cited source or executable receipt.
- Keep Worker fixtures pinned and execute them locally with the documented compatibility date and flags. Use a fresh disposable workspace for independent forward review.
- Treat acquisition attempts, corpus checks, QMD queries, and example receipts as different evidence. Update the report after checking each relevant result.
- Maintainership and review handoffs are defined in [the maintainer guide](maintainers/README.md).
