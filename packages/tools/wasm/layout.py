"""Resolve skill-owned inputs for shared tools and bundled releases."""

import os
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
CHECKOUT = PACKAGE.parents[2]
BUNDLED_SKILL = PACKAGE.parent.parent

EXAMPLE_OWNERS = {
    "benchmark": "wasm-tuning",
    "diagnose": "wasm-debugging",
    "go": "wasm-build",
    "rust-module": "wasm-build",
    "rust-worker": "wasm-build",
    "rust-worker-d1": "wasm-integration",
    "secondary-hosts": "wasm-testing",
    "tinygo": "wasm-build",
    "worker-abi": "wasm-design",
    "worker-compat": "wasm-testing",
    "worker-hot-path": "wasm-tuning",
    "worker-release": "wasm-deploy",
    "worker-security": "wasm-security",
}


def skill_root(name):
    explicit = os.environ.get("WASM_SKILL_ROOT")
    if explicit:
        return Path(explicit).resolve()
    if (BUNDLED_SKILL / "SKILL.md").is_file():
        return BUNDLED_SKILL
    return CHECKOUT / "content/skills/wasm" / name


def example(relative):
    name = relative.split("/", 1)[0]
    return skill_root(EXAMPLE_OWNERS[name]) / "assets/examples" / relative


def receipt(skill, relative):
    # A hosted study can consume a receipt owned by a different skill.
    root = CHECKOUT / "content/skills/wasm" / skill
    return root / "docs/reports/umbrella" / relative
