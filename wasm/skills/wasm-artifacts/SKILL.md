---
name: wasm-artifacts
description: Inspect existing .wasm binaries to identify core modules, components, or malformed files and report their callable interfaces. Use when the requested deliverable is an artifact inventory or a validated binary replacement that preserves a contract. For host-request traps in a valid guest, use Wasm debugging for the investigation and any disassembly it needs.
---

# Wasm artifacts

## Inspect existing bytes

For a valid guest with a runtime symptom, follow the debugging workflow through the failing request and use binary inspection there to localize the fault.

Open the shared [binary diagnosis guide](docs/refs/guides/diagnose.md) before running inspection commands. For an inventory that may include a component, also open the shared [component interface guide](docs/refs/wasm/component-compose.md) before classifying the inputs. Read these paths directly relative to this `SKILL.md`, including through a symlinked `docs/refs` directory.

Keep the input intact and record its path and SHA-256. Use `wasm-tools validate` and `wasm-tools print` to identify the binary encoding and check features against the declared host. For invalid bytes, report the diagnostic and offset. A recognizable header can identify the intended format even when validation fails.

Inventory imported and exported names, kinds and signatures, memory ownership and limits, start behavior, required features, and relevant standard and custom sections. Distinguish a core start section from exported startup functions such as `_start` or `_initialize`. For a component, recover the top-level WIT with `wasm-tools component wit` and distinguish its typed imports and exports from nested core definitions.

State what the bytes establish and what still needs a host test, including import resolution, initialization and actual return values or side effects. Report the exact callable export and any required setup. Record compiler or assembler, target, tool versions and intended runtime when known. For Workers, record compatibility date and flags.

## Transform on request

Write a separate replacement only when asked. Declare the invariants before rewriting, including the relevant ABI, startup, memory and required custom sections, and the known output or side effects. Use [ABI and linear memory](docs/refs/wasm/design/abi-memory.md) when the contract involves pointers, buffers or instance lifetimes. Pin the transformation tool and options. Validate both binaries, compare their inventories against the invariants, and exercise the same input through the consumer's normal entry point. Use a deliberately incompatible control to check that the consumer rejects a contract violation. Deliver the replacement, both hashes, observed interface differences, and the scoped behavior result. Route performance-budget decisions to tuning.

The [diagnosis fixture](examples/diagnose/README.md) demonstrates a valid core module with a required import and a truncated file. The [composition fixture](examples/secondary-hosts/README.md) demonstrates typed component inspection.
